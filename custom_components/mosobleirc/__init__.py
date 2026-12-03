from datetime import datetime, timedelta, timezone
import logging
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.exceptions import HomeAssistantError
from homeassistant.components import persistent_notification
from .api import Api, ApiError, AuthError
from .schedule import is_open, next_poll, NIGHT_MESSAGE
from .guard import value_for

DOMAIN='mosobleirc'
_LOGGER=logging.getLogger(__name__)

class Coordinator(DataUpdateCoordinator):
    def __init__(self,hass,entry):
        super().__init__(hass,_LOGGER,name=DOMAIN,config_entry=entry,update_interval=None)
        self.api=Api(async_get_clientsession(hass),entry.data['phone'],entry.data['password'])
        self.entry=entry
        self.store=Store(hass,1,f'{DOMAIN}.{entry.entry_id}')
        self.attempts={}
        self.cache=Store(hass,1,f'{DOMAIN}.cache.{entry.entry_id}')
        self.snapshot={'meters':{},'errors':{}}
        self.last_good=None
        self.status='Нет связи'
        self.fresh_ids=set()
        self.next_request=None
        self.refresh_lock=__import__('asyncio').Lock()

    @property
    def online(self):
        return is_open() and self.status=='Онлайн'

    def can_send(self, mid):
        return self.online and mid in self.fresh_ids

    async def load_cache(self):
        saved=await self.cache.async_load() or {}
        self.snapshot=saved.get('data') or self.snapshot
        self.last_good=saved.get('last_good')

    async def _async_update_data(self):
        async with self.refresh_lock:
            self.fresh_ids=set()
            if not is_open():
                self.status='Ночная пауза'
                self.next_request=next_poll()
                return self.snapshot
            try:
                result=await self.api.read()
            except AuthError:
                self.status='Ошибка авторизации'
                self.next_request=next_poll(minutes=120)
                return self.snapshot
            except ApiError:
                self.status='Нет связи'
                self.next_request=next_poll(minutes=15)
                return self.snapshot
            self.fresh_ids=set(result['meters'])
            if result['errors']:
                # Preserve prior values only when an object request fails.
                meters={mid:row for mid,row in self.snapshot['meters'].items()
                        if row.get('object_id') in result['errors']}
                meters.update(result['meters'])
                self.status='Онлайн' if self.fresh_ids else 'Нет связи'
            else:
                meters=result['meters']
                self.status='Онлайн'
            self.snapshot={'meters':meters,'errors':result['errors']}
            if self.status=='Онлайн':
                self.last_good=datetime.now(timezone.utc).isoformat()
            self.next_request=next_poll(minutes=120 if self.status=='Онлайн' and not result['errors'] else 15)
            await self.cache.async_save({'data':self.snapshot,'last_good':self.last_good})
            return self.snapshot

    async def tick(self,now):
        if self.next_request is None or now>=self.next_request or (not is_open() and self.status!='Ночная пауза'):
            await self.async_refresh()
            if self.online:
                await self.auto(now, refresh=False)
    async def send(self,mid):
        async with self.api.lock:
            if not is_open(): raise HomeAssistantError(NIGHT_MESSAGE)
            await self.async_refresh()
            if not self.can_send(mid): raise HomeAssistantError('Нет свежих данных счётчика. Передача заблокирована.')
            row=self.data['meters'].get(mid)
            if row is None: raise HomeAssistantError('Meter unavailable')
            info=row['valueSendInfo']
            period=info.get('willBeCountForPeriod') or {}
            if not period.get('year') or not period.get('month'): raise HomeAssistantError('Unknown settlement period')
            key=f'{mid}:{period["year"]}-{period["month"]}'
            if key in self.attempts: raise HomeAssistantError('Already attempted this period; verify in personal cabinet')
            entity=self.entry.options.get('source_'+mid)
            try: value=value_for(row,self.hass.states.get(entity) if entity else None,self.entry.options.get('max_delta',50))
            except ValueError as e: raise HomeAssistantError(str(e)) from e
            if not is_open(): raise HomeAssistantError(NIGHT_MESSAGE)
            self.attempts[key]={'value':value,'status':'pending'}
            await self.store.async_save(self.attempts)
            try:
                if not is_open(): raise HomeAssistantError(NIGHT_MESSAGE)
                await self.api.submit(mid,value)
                await self.async_refresh()
                new=(self.data or {}).get('meters',{}).get(mid,{}) if self.can_send(mid) else {}
                confirmed=new.get('valueSendInfo',{}).get('isValueSentForCurrentPeriod') and new.get('meter',{}).get('lastValue',{}).get('tariff1',{}).get('value') == value
                self.attempts[key]['status']='confirmed' if confirmed else 'unverified'
                await self.store.async_save(self.attempts)
                if not confirmed: raise HomeAssistantError('POST completed; acceptance not confirmed. Check cabinet; no automatic retry.')
            except ApiError as e: raise HomeAssistantError(f'Submission uncertain: {e}; check cabinet') from e
    async def auto(self,now,refresh=True):
        if not is_open(): return
        if not any(self.entry.options.get('auto_'+mid,self.entry.options.get('auto',False)) for mid in self.data['meters']): return
        if refresh: await self.async_refresh()
        if not self.online: return
        for mid,row in self.data['meters'].items():
            if not self.can_send(mid): continue
            if not self.entry.options.get('auto_'+mid,self.entry.options.get('auto',False)): continue
            info=row.get('valueSendInfo',{})
            if not self.entry.options.get('source_'+mid) or not info.get('isAbleToSendMeterValues') or not info.get('isInAllowedPeriod') or info.get('isValueSentForCurrentPeriod'): continue
            p=info.get('willBeCountForPeriod') or {}
            if f'{mid}:{p.get("year")}-{p.get("month")}' in self.attempts: continue
            try: await self.send(mid)
            except HomeAssistantError as e:
                persistent_notification.async_create(self.hass,f'Счётчик {mid}: {e}',title='МосОблЕИРЦ',notification_id=f'mosobleirc_{mid}')
            else:
                persistent_notification.async_create(self.hass,f'Счётчик {mid}: показания подтверждены',title='МосОблЕИРЦ',notification_id=f'mosobleirc_{mid}')

async def async_setup_entry(hass,entry):
    c=Coordinator(hass,entry)
    c.attempts=await c.store.async_load() or {}
    await c.load_cache()
    entry.runtime_data=c
    await c.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry,['sensor','button','binary_sensor','switch'])
    entry.async_on_unload(async_track_time_interval(hass,c.tick,timedelta(minutes=1)))
    return True

async def async_unload_entry(hass,entry):
    return await hass.config_entries.async_unload_platforms(entry,['sensor','button','binary_sensor','switch'])

from datetime import timedelta
import logging
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.exceptions import HomeAssistantError
from homeassistant.components import persistent_notification
from .api import Api, ApiError
from .guard import value_for

DOMAIN='mosobleirc'
_LOGGER=logging.getLogger(__name__)

class Coordinator(DataUpdateCoordinator):
    def __init__(self,hass,entry):
        super().__init__(hass,_LOGGER,name=DOMAIN,config_entry=entry,update_interval=timedelta(hours=2))
        self.api=Api(async_get_clientsession(hass),entry.data['phone'],entry.data['password'])
        self.entry=entry
        self.store=Store(hass,1,f'{DOMAIN}.{entry.entry_id}')
        self.attempts={}
    async def _async_update_data(self):
        try: return await self.api.read()
        except ApiError as e: raise UpdateFailed(str(e)) from e
    async def send(self,mid):
        async with self.api.lock:
            await self.async_refresh()
            if not self.last_update_success: raise HomeAssistantError('Cannot refresh meters')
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
            self.attempts[key]={'value':value,'status':'pending'}
            await self.store.async_save(self.attempts)
            try:
                await self.api.submit(mid,value)
                await self.async_refresh()
                new=(self.data or {}).get('meters',{}).get(mid,{}) if self.last_update_success else {}
                confirmed=new.get('valueSendInfo',{}).get('isValueSentForCurrentPeriod') and new.get('meter',{}).get('lastValue',{}).get('tariff1',{}).get('value') == value
                self.attempts[key]['status']='confirmed' if confirmed else 'unverified'
                await self.store.async_save(self.attempts)
                if not confirmed: raise HomeAssistantError('POST completed; acceptance not confirmed. Check cabinet; no automatic retry.')
            except ApiError as e: raise HomeAssistantError(f'Submission uncertain: {e}; check cabinet') from e
    async def auto(self,now):
        if not any(self.entry.options.get('auto_'+mid,self.entry.options.get('auto',False)) for mid in self.data['meters']): return
        await self.async_refresh()
        if not self.last_update_success: return
        for mid,row in self.data['meters'].items():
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
    await c.async_config_entry_first_refresh()
    entry.runtime_data=c
    await hass.config_entries.async_forward_entry_setups(entry,['sensor','button','binary_sensor','switch'])
    entry.async_on_unload(async_track_time_interval(hass,c.auto,timedelta(hours=2)))
    return True

async def async_unload_entry(hass,entry):
    return await hass.config_entries.async_unload_platforms(entry,['sensor','button','binary_sensor','switch'])

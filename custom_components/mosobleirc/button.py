from homeassistant.components.button import ButtonEntity
from homeassistant.components import persistent_notification
from .common import MeterEntity, discover_entities
from .guard import value_for
from .schedule import is_open, NIGHT_MESSAGE

class Send(MeterEntity,ButtonEntity):
    def __init__(self,c,mid): super().__init__(c,mid,'send','Передать показания')
    @property
    def available(self):
        if not super().available: return False
        if not self.coordinator.can_send(self.mid): return True
        try: value_for(self.row,self.source,self.coordinator.entry.options.get('max_delta',50))
        except (ValueError,KeyError): return False
        return True
    async def async_press(self): await self.coordinator.send(self.mid)

class Preview(MeterEntity,ButtonEntity):
    def __init__(self,c,mid): super().__init__(c,mid,'preview','Проверить готовность к отправке')
    async def async_press(self):
        c=self.coordinator
        if not is_open(): message=NIGHT_MESSAGE
        else:
            await c.async_refresh()
            message=None
        if message is not None: pass
        elif not c.can_send(self.mid) or not self.row: message='Нет свежих данных счётчика. Передача приостановлена.'
        else:
            info=self.row['valueSendInfo']; p=info.get('willBeCountForPeriod') or {}; key=f'{self.mid}:{p.get("year")}-{p.get("month")}'
            try:
                value=value_for(self.row,self.source,c.entry.options.get('max_delta',50),check_period=False)
                message=f'Показания к отправке: {value} м³. Проверка значения пройдена. '
                try:
                    value_for(self.row,self.source,c.entry.options.get('max_delta',50))
                    message+='Передача разрешена сервером. ' if p.get('year') and p.get('month') else 'Расчётный период неизвестен. '
                except ValueError: message+='Передача сейчас запрещена сервером. '
                if key in c.attempts: message+='За этот период уже зарегистрирована попытка отправки. '
            except (ValueError,KeyError) as e: message=f'Проверка не пройдена: {e}. '
            message+=f'Период приёма: {info.get("meterIndicationDate")}. '
        persistent_notification.async_create(self.hass,message+' POST не выполнялся.',title='МосОблЕИРЦ — проверка',notification_id=f'mosobleirc_preview_{c.entry.entry_id}_{self.mid}')

async def async_setup_entry(hass,entry,async_add_entities):
    discover_entities(entry.runtime_data,entry,async_add_entities,lambda c,m:[Send(c,m),Preview(c,m)],True)

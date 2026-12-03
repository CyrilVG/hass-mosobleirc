from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.core import callback
from .common import device, MeterEntity, discover_entities, supported
from .guard import value_for
from datetime import date, datetime
from decimal import Decimal
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.util import dt as dt_util

class Meter(CoordinatorEntity,SensorEntity):
    _attr_has_entity_name=True
    _attr_name='Последние показания'
    def __init__(self,c,mid):
        super().__init__(c)
        self.mid=mid
        m=c.data['meters'][mid]['meter']
        self._attr_unique_id=f'{c.entry.entry_id}_{mid}_reading'
        self._attr_device_info=device(c,mid)
        self._attr_native_unit_of_measurement={'METERS':'m³'}.get(m.get('unit'))
    @property
    def available(self): return super().available and self.mid in self.coordinator.data['meters']
    @property
    def native_value(self):
        return ((self.coordinator.data['meters'].get(self.mid,{}).get('meter',{}).get('lastValue') or {}).get('total') or {}).get('value')
    @property
    def extra_state_attributes(self):
        row=self.coordinator.data['meters'].get(self.mid,{})
        m=row.get('meter',{}); i=row.get('valueSendInfo',{}); last=m.get('lastValue') or {}
        return {'meter_id':self.mid,'number':m.get('number'),'type':m.get('type'),'object':row.get('object_name'),'verification_deadline':m.get('attorneyDeadline'),'last_received':last.get('receivedDate'),'status':last.get('status'),'period':i.get('meterIndicationDate'),'settlement_period':i.get('willBeCountForPeriod'),'can_send':self.coordinator.can_send(self.mid) and i.get('isAbleToSendMeterValues'),'in_allowed_period':i.get('isInAllowedPeriod'),'sent':i.get('isValueSentForCurrentPeriod'),'source':self.coordinator.entry.options.get('source_'+self.mid)}

class Status(CoordinatorEntity,SensorEntity):
    _attr_name='МосОблЕИРЦ — ошибки объектов'
    def __init__(self,c):
        super().__init__(c); self._attr_unique_id=c.entry.entry_id+'_errors'
    @property
    def native_value(self): return len(self.coordinator.data['errors'])
    @property
    def extra_state_attributes(self): return {'errors':self.coordinator.data['errors']}

class ServerStatus(CoordinatorEntity,SensorEntity):
    _attr_name='МосОблЕИРЦ — состояние сервера'
    def __init__(self,c):
        super().__init__(c)
        self._attr_unique_id=c.entry.entry_id+'_server_status'
    @property
    def native_value(self): return self.coordinator.status
    @property
    def extra_state_attributes(self):
        c=self.coordinator
        return {'Последнее успешное обновление':c.last_good,
                'Следующий запрос':c.next_request.isoformat() if c.next_request else None,
                'Возраст данных, мин':round((dt_util.utcnow()-datetime.fromisoformat(c.last_good)).total_seconds()/60) if c.last_good else None,
                'Режим работы':'06:00–23:00 МСК'}

class Detail(MeterEntity,SensorEntity):
    def __init__(self,c,mid,key,name,kind=None):
        super().__init__(c,mid,key,name)
        self.key=key
        if kind=='volume': self._attr_native_unit_of_measurement='m³'
        elif kind=='date': self._attr_device_class=SensorDeviceClass.DATE
        elif kind=='timestamp': self._attr_device_class=SensorDeviceClass.TIMESTAMP
    @property
    def native_value(self):
        m=self.row.get('meter',{}); i=self.row.get('valueSendInfo',{}); last=m.get('lastValue') or {}; period=i.get('meterIndicationDate') or {}
        if self.key=='source': return float(self.source_value) if self.source_value is not None else None
        if self.key=='delta':
            previous=(last.get('tariff1') or {}).get('value')
            return float(self.source_value-Decimal(str(previous))) if previous is not None and self.source_value is not None else None
        if self.key=='candidate':
            try: return value_for(self.row,self.source,self.coordinator.entry.options.get('max_delta',50),check_period=False)
            except (ValueError,KeyError): return None
        try:
            if self.key=='received': return dt_util.parse_datetime(last.get('receivedDate') or '')
            if self.key=='verification': return date.fromisoformat(m.get('attorneyDeadline') or '')
            if self.key in ('start','end'): return datetime.strptime(period.get('fromDate' if self.key=='start' else 'toDate') or '', '%d-%m-%Y').date()
        except (ValueError,TypeError): return None

async def async_setup_entry(hass,entry,async_add_entities):
    c=entry.runtime_data
    async_add_entities([Status(c),ServerStatus(c)])
    def factory(c,mid):
        entities=[Meter(c,mid),Detail(c,mid,'received','Дата последней передачи','timestamp'),Detail(c,mid,'verification','Поверка до','date'),Detail(c,mid,'start','Начало приёма','date'),Detail(c,mid,'end','Конец приёма','date')]
        if supported(c.data['meters'][mid]):
            entities.extend(Detail(c,mid,k,n,'volume') for k,n in [('source','Текущие показания источника'),('delta','Расход с последней передачи'),('candidate','Показания к отправке')])
        return entities
    discover_entities(c,entry,async_add_entities,factory)

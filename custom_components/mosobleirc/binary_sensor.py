from homeassistant.components.binary_sensor import BinarySensorEntity
from .common import MeterEntity, discover_entities

class Flag(MeterEntity,BinarySensorEntity):
    def __init__(self,c,mid,key,name):
        super().__init__(c,mid,key,name); self.key=key
    @property
    def is_on(self):
        info=self.row.get('valueSendInfo',{})
        if self.key=='allowed': return bool(self.coordinator.can_send(self.mid) and info.get('isAbleToSendMeterValues') and info.get('isInAllowedPeriod') and not info.get('isAutomaticModeOnly') and not info.get('isValueSentForCurrentPeriod'))
        return info.get('isValueSentForCurrentPeriod')

async def async_setup_entry(hass,entry,async_add_entities):
    discover_entities(entry.runtime_data,entry,async_add_entities,lambda c,m:[Flag(c,m,'allowed','Передача разрешена'),Flag(c,m,'sent','Показания переданы за период')])

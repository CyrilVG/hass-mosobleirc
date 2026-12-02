from homeassistant.components.switch import SwitchEntity
from .common import MeterEntity, discover_entities

class Auto(MeterEntity,SwitchEntity):
    def __init__(self,c,mid): super().__init__(c,mid,'auto','Автоматическая передача')
    @property
    def is_on(self): return self.coordinator.entry.options.get('auto_'+self.mid,self.coordinator.entry.options.get('auto',False))
    async def _set(self,value):
        entry=self.coordinator.entry
        self.hass.config_entries.async_update_entry(entry,options={**entry.options,'auto_'+self.mid:value})
        self.async_write_ha_state()
    async def async_turn_on(self,**kwargs): await self._set(True)
    async def async_turn_off(self,**kwargs): await self._set(False)

async def async_setup_entry(hass,entry,async_add_entities):
    discover_entities(entry.runtime_data,entry,async_add_entities,lambda c,m:[Auto(c,m)],True)

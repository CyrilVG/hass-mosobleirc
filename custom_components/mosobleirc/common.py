from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.core import callback
from decimal import Decimal, InvalidOperation

TYPES={'ColdWater':'Холодная вода','HotWater':'Горячая вода'}

def supported(row):
    m=row['meter']
    return m.get('type') in TYPES and m.get('tariffCount')==1 and m.get('unit')=='METERS'

def device(c,mid):
    m=c.data['meters'][mid]['meter']
    return DeviceInfo(identifiers={('mosobleirc',f'{c.entry.entry_id}_{mid}')},name=f'{TYPES.get(m.get("type"),m.get("type"))} {m.get("number")}',manufacturer='МосОблЕИРЦ')

class MeterEntity(CoordinatorEntity):
    _attr_has_entity_name=True
    def __init__(self,c,mid,key,name):
        super().__init__(c)
        self.mid=mid
        self._attr_unique_id=f'{c.entry.entry_id}_{mid}_{key}'
        self._attr_name=name
        self._attr_device_info=device(c,mid)
    @property
    def row(self): return (self.coordinator.data or {}).get('meters',{}).get(self.mid,{})
    @property
    def available(self): return super().available and bool(self.row)
    @property
    def source(self):
        eid=self.coordinator.entry.options.get('source_'+self.mid)
        return self.hass.states.get(eid) if eid else None
    @property
    def source_value(self):
        s=self.source
        if s is None or s.attributes.get('unit_of_measurement') not in ('m³','m3'): return None
        try:
            v=Decimal(s.state)
            return v if v.is_finite() and v>=0 else None
        except (InvalidOperation,TypeError): return None
    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        eid=self.coordinator.entry.options.get('source_'+self.mid)
        if eid: self.async_on_remove(async_track_state_change_event(self.hass,[eid],self._source_changed))
    @callback
    def _source_changed(self,event): self.async_write_ha_state()

def discover_entities(c,entry,add,factory,only_supported=False):
    seen=set()
    @callback
    def discover():
        new={mid for mid,row in c.data['meters'].items() if not only_supported or supported(row)}-seen
        seen.update(new)
        if new: add([entity for mid in sorted(new) for entity in factory(c,mid)])
    discover()
    entry.async_on_unload(c.async_add_listener(discover))

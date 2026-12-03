import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig, TextSelector, TextSelectorConfig, TextSelectorType
from .api import Api, ApiError, AuthError
from .common import TYPES
from .schedule import is_open

class Flow(config_entries.ConfigFlow, domain='mosobleirc'):
    VERSION = 1
    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            phone = user_input['phone'].strip()
            await self.async_set_unique_id(phone)
            self._abort_if_unique_id_configured()
            api = Api(async_get_clientsession(self.hass),phone,user_input['password'])
            try:
                if not is_open(): raise ApiError('night_pause')
                await api.login()
            except AuthError: errors['base']='invalid_auth'
            except ApiError: errors['base']='night_pause' if not is_open() else 'cannot_connect'
            else: return self.async_create_entry(title='МосОблЕИРЦ • '+phone[-4:],data={**user_input,'phone':phone})
        return self.async_show_form(step_id='user',data_schema=vol.Schema({vol.Required('phone'):str,vol.Required('password'):TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}),errors=errors)

    @staticmethod
    def async_get_options_flow(config_entry):
        return Options()

class Options(config_entries.OptionsFlowWithReload):
    async def async_step_init(self,user_input=None):
        if user_input is not None:
            return self.async_create_entry(title='',data={**self.config_entry.options, **user_input})
        runtime = getattr(self.config_entry,'runtime_data',None)
        rows = (getattr(runtime,'data',None) or {}).get('meters',{})
        old = self.config_entry.options
        fields = {vol.Required('auto',default=old.get('auto',False)):bool,vol.Required('max_delta',default=old.get('max_delta',50)):vol.All(vol.Coerce(float),vol.Range(min=0.001,max=100000))}
        descriptions=[]
        for mid,row in rows.items():
            m=row['meter']
            if m.get('type') not in ('ColdWater','HotWater') or m.get('tariffCount') != 1: continue
            key='source_'+mid
            fields[vol.Optional(key,description={'suggested_value':old.get(key)})]=EntitySelector(EntitySelectorConfig(domain='sensor'))
            descriptions.append(f'{key}: {TYPES.get(m.get("type"),m.get("type"))} №{m.get("number")} — {row["object_name"]}')
        for key in old:
            if key.startswith('source_') and key[7:] not in rows:
                fields[vol.Optional(key,description={'suggested_value':old[key]})]=EntitySelector(EntitySelectorConfig(domain='sensor'))
                descriptions.append(f'{key}: сохранённая привязка')
        return self.async_show_form(step_id='init',data_schema=vol.Schema(fields),description_placeholders={'meters':'\n'.join(descriptions)})

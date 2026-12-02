import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig, TextSelector, TextSelectorConfig, TextSelectorType
from .api import Api, ApiError, AuthError
from .common import TYPES

class Flow(config_entries.ConfigFlow, domain='mosobleirc'):
    VERSION = 1
    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            phone = user_input['phone'].strip()
            await self.async_set_unique_id(phone)
            self._abort_if_unique_id_configured()
            api = Api(async_get_clientsession(self.hass),phone,user_input['password'])
            try: await api.login()
            except AuthError: errors['base']='invalid_auth'
            except ApiError: errors['base']='cannot_connect'
            else: return self.async_create_entry(title='МосОблЕИРЦ • '+phone[-4:],data={**user_input,'phone':phone})
        return self.async_show_form(step_id='user',data_schema=vol.Schema({vol.Required('phone'):str,vol.Required('password'):TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}),errors=errors)

    @staticmethod
    def async_get_options_flow(config_entry):
        return Options()

class Options(config_entries.OptionsFlowWithReload):
    async def async_step_init(self,user_input=None):
        if user_input is not None:
            return self.async_create_entry(title='',data={**user_input, **{k:v for k,v in self.config_entry.options.items() if k.startswith('auto_')}})
        rows = self.config_entry.runtime_data.data['meters']
        old = self.config_entry.options
        fields = {vol.Required('auto',default=old.get('auto',False)):bool,vol.Required('max_delta',default=old.get('max_delta',50)):vol.All(vol.Coerce(float),vol.Range(min=0.001,max=100000))}
        descriptions=[]
        for mid,row in rows.items():
            m=row['meter']
            if m.get('type') not in ('ColdWater','HotWater') or m.get('tariffCount') != 1: continue
            key='source_'+mid
            fields[vol.Optional(key,description={'suggested_value':old.get(key)})]=EntitySelector(EntitySelectorConfig(domain='sensor'))
            descriptions.append(f'{key}: {TYPES.get(m.get("type"),m.get("type"))} №{m.get("number")} — {row["object_name"]}')
        return self.async_show_form(step_id='init',data_schema=vol.Schema(fields),description_placeholders={'meters':'\n'.join(descriptions)})

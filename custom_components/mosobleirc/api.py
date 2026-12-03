import asyncio
import aiohttp

BASE = 'https://lkk.mosobleirc.ru'
class ApiError(Exception): pass
class AuthError(ApiError): pass

class Api:
    def __init__(self, session, phone, password):
        self.session, self.phone, self.password = session, phone, password
        self.token = None
        self.lock = asyncio.Lock()

    async def request(self, method, path, payload=None, auth=True):
        for attempt in range(2):
            if auth and not self.token:
                await self.login()
            headers = {'Content-Type': 'application/json'}
            if auth: headers['X-Auth-Tenant-Token'] = self.token
            try:
                async with self.session.request(method, BASE + path, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30), allow_redirects=False) as r:
                    status = r.status
                    try: data = await r.json(content_type=None)
                    except ValueError: data = None
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                raise ApiError('Network error or timeout') from e
            if status == 401 and auth and method == 'GET' and attempt == 0:
                self.token = None
                continue
            if not 200 <= status < 300:
                code = data.get('errorCode', '') if isinstance(data, dict) else ''
                exc = AuthError if not auth and status in (400,401,403) else ApiError
                raise exc(f'HTTP {status} {code}')
            if isinstance(data, dict) and (data.get('success') is False or data.get('errorCode') or data.get('errors')):
                raise (AuthError if not auth else ApiError)('API rejected request')
            return data
        raise ApiError('Authorization expired')

    async def login(self):
        data = await self.request('POST','/api/tenants-registration/v2/login', {'phone':self.phone,'password':self.password,'loginMethod':'PERSONAL_OFFICE'}, auth=False)
        if not isinstance(data,dict) or not data.get('success') or not data.get('token'): raise AuthError('Login failed')
        self.token = data['token']

    async def read(self):
        data = await self.request('GET','/api/api/clients/configuration-items')
        if not isinstance(data,dict) or not isinstance(data.get('items'),list): raise ApiError('Unexpected objects response')
        meters, errors = {}, {}
        for item in data['items']:
            oid = str(item['id'])
            try:
                rows = await self.request('GET',f'/api/api/clients/meters/for-item/{oid}')
                if not isinstance(rows,list): raise ApiError('Unexpected meters response')
                for row in rows:
                    meters[str(row['meter']['id'])] = {**row,'object_name':item.get('name',oid),'object_id':oid}
            except AuthError: raise
            except ApiError as e: errors[oid] = str(e)
        return {'meters':meters,'errors':errors}

    async def submit(self, mid, value):
        return await self.request('POST',f'/api/api/clients/meters/{int(mid)}/values?withOptionalCheck=true', {'value1':value})

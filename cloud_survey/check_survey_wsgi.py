"""Build-time check of the private API integration. Network-free. No actual accounts."""
from http.cookies import SimpleCookie
import io
import json
import secrets
from unittest.mock import patch

from api import cloud
import accounts
import survey_forms
import survey_service


def check():
    token = secrets.token_hex(32)
    name = 'test123'
    link = 'https://docs.google.com/forms/d/e/0123456789abcdefgh/viewform'
    question = '불편했던 점은?'
    fields = [dict(title=question,field='123',kind='text')]
    record = dict(url=link,answers=[dict(question=question,answer='안내판이 작아요.',field='123')])
    class DB:
        rev = 0
        doc = dict(url='',answers=[])
        def post(self, path, body):
            assert path=='/rest/v1/rpc/lucky_survey'
            assert body['guard']==accounts.mac('lucky.accounts.rpc.v1')
            if body['sid']!=accounts.digest(token) or body['actor']!=name:
                return dict(status=401)
            op = body['operation']
            assert body['event_id']=='item-abc'
            if op in ('draft','read'):
                return dict(ok=True)
            if op in ('save','prepare') and body['expected_rev']!=self.rev:
                return dict(status=409)
            if op=='save':
                self.rev+=1
                self.doc=body['document']
            return dict(rev=self.rev,document=self.doc)
    db=DB()
    def send(action,expect=200,account=name,key=token,origin='https://example.org',**data):
        payload=json.dumps(dict(id='item-abc',action=action,**data),ensure_ascii=False).encode()
        env=dict(REQUEST_METHOD='POST',HTTP_HOST='example.org',HTTP_ORIGIN=origin,
                 QUERY_STRING='op=survey',CONTENT_LENGTH=str(len(payload)),CONTENT_TYPE='application/json',
                 REMOTE_ADDR='127.0.0.1',HTTP_COOKIE=cloud.COOKIE+'account='+key,
                 HTTP_X_LUCKY_ACCOUNT=account)
        env['wsgi.input']=io.BytesIO(payload)
        status=[]
        def start(code,headers):
            status.append(int(code.split()[0]))
            assert any(k.lower()=='cache-control' and 'no-store' in v for k,v in headers)
        result=json.loads(b''.join(cloud.app(env,start)))
        assert (status[0]==expect if isinstance(expect,int) else status[0] in expect),(action,status,expect)
        if status[0]>=400:
            assert 'error' in result
        return result
    with patch.dict('os.environ',LUCKY_ACCOUNT_KEY=secrets.token_hex(32)), \
         patch.object(cloud,'db_client',return_value=db), \
         patch.object(survey_forms,'scrape',return_value=dict(url=link,questions=fields)), \
         patch.object(survey_forms,'draft',return_value={'draft':'의자 수를 늘려 주세요.'}) as model:
        send('load',401,key='')
        send('load',401,account='stale_user')
        send('load',(400,403),origin='https://untrusted.example')
        assert send('load')['rev']==0
        assert send('read',url=link)['questions']==fields
        send('draft',422,question=question,notes='의자 수',consent=False)
        model.assert_not_called()
        assert send('draft',question=question,notes='의자 수',consent=True)['draft']
        assert send('save',rev=0,document=record)['rev']==1
        send('save',409,rev=0,document=record)
        assert send('load')['document']==record
        assert send('prepare',rev=1)['filled']==1
        send('submit',422)
        test=dict(url='',answers=[dict(question='건의 사항 '+str(i),field='',answer='좋아요 '*224) for i in range(5)])
        assert send('save',rev=1,document=test)['rev']==2
        assert send('save',rev=2,document=dict(url='',answers=[]))['rev']==3
        print('CHECK survey WSGI OK',flush=True)

check()

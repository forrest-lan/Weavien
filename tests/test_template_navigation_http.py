"""Real HTTP requests, including WebView2-style navigation metadata."""
import json
from urllib.parse import urlsplit
from http.client import HTTPConnection
import pytest
from weavien.interfaces.http_runtime import RuntimeServer

@pytest.fixture
def server(tmp_path):
    (tmp_path/'template-editor.html').write_text('<!doctype html><title>Templates</title>')
    (tmp_path/'js').mkdir();(tmp_path/'js'/'template.js').write_text('console.log("ready")')
    instance=RuntimeServer(tmp_path, lambda method,args: {'ok':True}); instance.start()
    try: yield instance
    finally: instance.stop()

def request(server,path,headers=None,method='GET',body=None):
    connection=HTTPConnection('127.0.0.1',server.port,timeout=5)
    connection.request(method,path,body=body,headers=headers or {})
    response=connection.getresponse();result=(response.status,response.read());connection.close();return result

def native_headers():
    return {'Sec-Fetch-Site':'cross-site','Sec-Fetch-Mode':'navigate','Sec-Fetch-Dest':'document'}

def test_native_navigation_and_reload_serve_page(server):
    parsed=urlsplit(server.template_editor_url);path=parsed.path+'?'+parsed.query
    for _ in range(2):
        status,body=request(server,path,native_headers())
        assert status==200 and b'<title>Templates</title>' in body
    assert server.token not in server.template_editor_url
    assert request(server,'/js/template.js',{'Sec-Fetch-Site':'same-origin'})[0]==200
    assert request(server,'/template-editor.html',{'Sec-Fetch-Site':'same-origin'})[0]==200

@pytest.mark.parametrize('path',['/template-editor.html','/template-editor.html?wv-window=wrong','/runtime-config','/api/invoke'])
def test_cross_site_without_matching_page_capability_is_denied(server,path):
    status,body=request(server,path,native_headers())
    assert status==403 and json.loads(body)['error']=='cross_site_request'

def test_navigation_capability_does_not_unlock_other_requests(server):
    query=urlsplit(server.template_editor_url).query
    assert request(server,'/runtime-config?'+query,native_headers())[0]==403
    assert request(server,'/template-editor.html?'+query,{**native_headers(),'Sec-Fetch-Mode':'cors','Sec-Fetch-Dest':'empty'})[0]==403
    assert request(server,'/template-editor.html?'+query,{**native_headers(),'Host':'untrusted.example'})[0]==403
    assert request(server,'/api/invoke?'+query,native_headers(),method='POST',body='{}')[0]==403
    assert request(server,'/api/invoke',{'Sec-Fetch-Site':'same-origin'},method='POST',body='{}')[0]==403

def test_window_keeps_authorized_navigation_url(server):
    from hosts.template_editor_window import TemplateEditorWindow
    owner=TemplateEditorWindow(None,server.app_url,editor_url=server.template_editor_url)
    assert owner.url==server.template_editor_url

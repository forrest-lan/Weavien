"""Offline fake-server checks; no real API keys or cloud requests."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from services.ai.providers.external import OpenAICompatibleProvider
from services.ai.providers.base import ProviderError
from services.ai.model_service import AIService


class MockHandler(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        size = int(self.headers['Content-Length'])
        raw = json.loads(self.rfile.read(size))
        self.requests.append((self.path, self.headers.get('Authorization'), raw))
        assert self.path == '/v1/chat/completions'
        self.send_response(200)
        if raw.get('stream'):
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            for data in [{'choices':[{'delta':{'content':'你好'}, 'finish_reason':None}]},
                         {'choices':[{'delta':{},'finish_reason':'stop'}]}]:
                self.wfile.write(('data: '+json.dumps(data)+'\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
            self.wfile.flush()
        else:
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            reply = {'role':'assistant','content':'OK'}
            if raw.get('tools'):
                reply['tool_calls'] = [{'id':'1','type':'function','function':{'name':'tool_notes_search','arguments':'{}'}}]
            self.wfile.write(json.dumps({'choices':[{'message':reply}]}).encode())


@pytest.fixture
def fake_api():
    MockHandler.requests = []
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), MockHandler)
    thread = Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{httpd.server_port}/v1'
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()


def test_chat_stream_and_tools(fake_api):
    p = OpenAICompatibleProvider({'api_base_url':fake_api,'api_model':'test','_api_key':'unit-secret'})
    assert p.chat([{'role':'user','content':'x'}]) == 'OK'
    assert list(p.stream([{'role':'user','content':'x'}],request_id='1')) == ['你好']
    result = p.complete_with_tools([{'role':'user','content':'x'}], tools=[{'type':'function','function':{'name':'tool_notes_search','parameters':{'type':'object'}}}])
    assert result['tool_calls'][0]['function']['name'] == 'tool_notes_search'
    assert len(MockHandler.requests) == 3
    assert all(auth=='Bearer unit-secret' and payload['model']=='test' for _,auth,payload in MockHandler.requests)
    p.shutdown()


def test_connection_and_no_key_in_config(fake_api, tmp_path, monkeypatch):
    monkeypatch.setenv('WEAVIEN_CLOUD_API_KEY','from-env')
    path = tmp_path / 'ai_config.json'
    service = AIService(path)
    result = service.test_connection({'provider':'openai-compatible','api_base_url':fake_api,'api_model':'my-model'})
    assert result['ok'] is True
    service.update_config({'provider':'openai-compatible','api_base_url':fake_api,'api_model':'my-model'})
    assert service.config_snapshot()['hasApiKey'] is True
    assert 'from-env' not in path.read_text()
    assert 'api_key' not in path.read_text()
    assert service.complete('hello')['text'] == 'OK'
    service.update_config({'provider':'llama.cpp'})
    assert service.status()['provider'] == 'llama.cpp'
    service.shutdown()


@pytest.mark.parametrize('url', ['http://api.example.com/v1', 'file:///etc/passwd', 'https://x@api.example.com/v1','https://api.example.com/v1?secret=yes'])
def test_invalid_urls(url):
    with pytest.raises(ProviderError):
        OpenAICompatibleProvider({'api_base_url':url,'api_model':'model','_api_key':'secret'})

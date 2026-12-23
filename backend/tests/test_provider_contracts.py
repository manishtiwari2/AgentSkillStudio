"""Exercise real adapters at the HTTP boundary without network or credentials."""
import json

import httpx
import pytest

from app.providers import get_provider
from app.providers.base import ProviderError, ProviderRequest
from app.providers.pricing import configured_rates


CASES = {
    'openai': ('/v1/chat/completions', {'choices': [{'message': {'content': 'hello'}}]},
               {'usage': {'prompt_tokens': 12, 'completion_tokens': 5}}),
    'anthropic': ('/v1/messages', {'content': [{'type': 'text', 'text': 'hel'},
                                               {'type': 'text', 'text': 'lo'}]},
                  {'usage': {'input_tokens': 12, 'output_tokens': 5}}),
    'gemini': ('/v1beta/models/alias:generateContent',
               {'candidates': [{'content': {'parts': [{'text': 'he'}, {'text': 'llo'}]}}]},
               {'usageMetadata': {'promptTokenCount': 12, 'candidatesTokenCount': 5}}),
    'ollama': ('/api/generate', {'response': 'hello'}, {'prompt_eval_count': 12, 'eval_count': 5}),
}


@pytest.fixture(params=CASES)
def provider(request, monkeypatch):
    name = request.param
    monkeypatch.setenv(f'{name.upper()}_API_KEY', 'test-only')
    monkeypatch.setenv('OLLAMA_BASE_URL', 'http://example.invalid/')
    monkeypatch.delenv('PROVIDER_PRICING_JSON', raising=False)
    return get_provider(name)


@pytest.fixture
def intercept(monkeypatch):
    client = httpx.AsyncClient

    def install(handler):
        transport = httpx.MockTransport(handler)
        monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: client(transport=transport, **kw))

    return install


@pytest.mark.asyncio
async def test_request_and_usage(provider, intercept, monkeypatch):
    name = provider.name
    path, content, counts = CASES[name]
    model_field = 'modelVersion' if name == 'gemini' else 'model'

    def handle(request):
        assert request.method == 'POST' and request.url.path == path
        assert 'test-only' not in str(request.url)
        body = json.loads(request.content)
        if name == 'gemini':
            assert request.headers['x-goog-api-key'] == 'test-only'
            assert body['contents'] == [{'parts': [{'text': 'ask'}]}]
            assert body['generationConfig'] == {'maxOutputTokens': 40, 'temperature': 0.1}
        elif name == 'ollama':
            assert body == {'model': 'alias', 'prompt': 'ask', 'stream': False,
                            'options': {'num_predict': 40, 'temperature': 0.1}}
        else:
            if name == 'openai':
                assert request.headers['authorization'] == 'Bearer test-only'
            else:
                assert request.headers['x-api-key'] == 'test-only'
                assert request.headers['anthropic-version'] == '2023-06-01'
            assert body == {'model': 'alias', 'messages': [{'role': 'user', 'content': 'ask'}],
                            'max_tokens': 40, 'temperature': 0.1}
        return httpx.Response(200, json={**content, **counts, model_field: 'resolved'})

    intercept(handle)
    req = ProviderRequest('ask', model='alias', max_tokens=40, temperature=0.1)
    result = await provider.generate(req)
    assert (result.provider, result.model, result.text) == (name, 'resolved', 'hello')
    assert (result.input_tokens, result.output_tokens) == (12, 5)
    assert result.estimated_cost_usd is None
    for rate, expected in [(2, 44 / 1_000_000), (0, 0.0)]:
        rates = {'input': rate, 'output': 2 * rate}
        monkeypatch.setenv('PROVIDER_PRICING_JSON', json.dumps({name: {'resolved': rates}}))
        priced = await provider.generate(req)
        assert priced.estimated_cost_usd == expected
        assert priced.rates_per_million == rates


@pytest.mark.asyncio
async def test_usage_fallback_is_not_billed(provider, intercept, monkeypatch):
    model = provider.default_model()
    config = {provider.name: {model: {'input': 1, 'output': 2}}}
    monkeypatch.setenv('PROVIDER_PRICING_JSON', json.dumps(config))
    intercept(lambda request: httpx.Response(200, json=CASES[provider.name][1]))
    response = await provider.generate(ProviderRequest('abcdefgh'))
    assert response.model == model
    assert (response.input_tokens, response.output_tokens) == (2, 1)
    assert response.estimated_cost_usd is None


@pytest.mark.asyncio
@pytest.mark.parametrize('failure,expected', [
    ('http', 'Provider returned HTTP 429'), ('timeout', 'Provider request timed out'),
    ('connection', 'Provider request failed'), ('missing', 'Invalid provider response'),
    ('non-json', 'Invalid provider response'), ('invalid-count', 'Invalid provider response'),
])
async def test_errors(provider, intercept, failure, expected):
    def handle(request):
        if failure == 'timeout':
            raise httpx.ReadTimeout('private detail')
        if failure == 'connection':
            raise httpx.ConnectError('private detail')
        if failure == 'http':
            return httpx.Response(429, text='private detail')
        if failure == 'non-json':
            return httpx.Response(200, text='private detail')
        if failure == 'invalid-count':
            _, content, counts = CASES[provider.name]
            return httpx.Response(200, json={**content, **dict.fromkeys(counts, -1)})
        return httpx.Response(200, json={})

    intercept(handle)
    with pytest.raises(ProviderError) as error:
        await provider.generate(ProviderRequest('ask'))
    assert str(error.value) == expected


@pytest.mark.parametrize('bad', [None, True, -3, '0', 10**400, float('inf'), float('nan')])
def test_bad_rates_are_not_free(monkeypatch, bad):
    config = {'ollama': {'example': {'input': 0, 'output': bad}}}
    monkeypatch.setenv('PROVIDER_PRICING_JSON', json.dumps(config))
    assert configured_rates('ollama', 'example') is None


def test_execution_error_and_cost(intercept, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    monkeypatch.setenv('OLLAMA_BASE_URL', 'http://example.invalid/')
    monkeypatch.delenv('PROVIDER_PRICING_JSON', raising=False)
    payload = {'task': 'test', 'provider': 'ollama', 'max_retries': 0}
    with TestClient(app) as client:
        intercept(lambda request: httpx.Response(503, text='private detail'))
        failed = client.post('/api/v1/executions', json=payload)
        assert failed.status_code == 502
        error = failed.json()['error']
        assert error['code'] == 'provider_error' and error['details']['execution_id']
        assert error['message'] == 'Provider returned HTTP 503'
        intercept(lambda request: httpx.Response(200, json={'model': 'resolved', 'response': 'ok'}))
        done = client.post('/api/v1/executions', json=payload)
        assert done.status_code == 202
        assert done.json()['model'] == 'resolved' and done.json()['cost_usd'] is None


def test_unknown_cost_suppresses_only_cost_comparison():
    from app.evaluation.metrics import compare_conditions

    free = {'estimated_cost_usd': 0.0}
    unknown = {'estimated_cost_usd': None}
    report = compare_conditions([free, free], [free, unknown])
    assert report['baseline']['mean_cost_usd'] == 0
    assert report['skill_assisted']['mean_cost_usd'] is None
    assert report['differences']['mean_cost_usd'] == {'absolute': None, 'percentage': None}
    assert report['paired_analysis']['metrics']['estimated_cost_usd']['paired_deltas'] == []
    assert report['paired_analysis']['metrics']['task_success']['paired_deltas'] == [0, 0]


def test_benchmark_preserves_unpriced_runs_and_failures(intercept, monkeypatch):
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    from app.main import app, SessionLocal
    from app.models import BenchmarkTask, EvaluationMetric
    from app.services import benchmark

    monkeypatch.delenv('PROVIDER_PRICING_JSON', raising=False)
    monkeypatch.setenv('OLLAMA_BASE_URL', 'http://example.invalid/')
    replies = iter([httpx.Response(200, json={'model': 'resolved', 'response': 'ok',
                                             'prompt_eval_count': 3, 'eval_count': 2}),
                    httpx.Response(503, text='private detail')])
    intercept(lambda request: next(replies))
    sandbox = SimpleNamespace(timed_out=False, elapsed_ms=1, returncode=0,
                              stdout='', stderr='', backend='test')
    monkeypatch.setattr(benchmark, 'run_files', lambda files, command: sandbox)
    with TestClient(app) as client, SessionLocal() as db:
        task = db.query(BenchmarkTask).filter_by(split='dev').first()
        report = benchmark.run_benchmark(db, task.slug, provider_name='ollama')
        detail = client.get(f"/api/v1/benchmarks/{report['experiment_id']}").json()
        runs = sorted(detail['runs'], key=lambda r: r['condition'])
        assert runs[0]['model'] == 'resolved' and runs[0]['output_tokens'] == 2
        assert runs[1]['status'] == 'failed' and runs[1]['error'] == 'Provider returned HTTP 503'
        assert all(r['cost_usd'] is None for r in runs)
        assert report['summary']['paired_analysis']['n'] == 1
        assert report['summary']['baseline']['mean_cost_usd'] is None
        assert client.get('/api/v1/dashboard/stats').json()['avg_cost_usd'] is None
        for run in runs:
            metrics = db.query(EvaluationMetric).filter_by(run_id=run['id']).all()
            names = {metric.name for metric in metrics}
            assert 'task_success' in names and 'estimated_cost_usd' not in names

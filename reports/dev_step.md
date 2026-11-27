# LangChain report assistant 구현 프로젝트: 요구사항에서 시스템 설계와 구현까지

## 1. 초기 설정 [`요구사항 B-01, B-02`]

### initial project structure setup
SRS에 제시된 폴더 구조와 파일들을 생성한다. 파일은 빈 내용으로 시작한다.

### app/main.py 작성
REST API의 각 메소드에 맞는 엔드포인트를 구현한다. 

### FastAPI 서버 실행
[문제] 8000포트를 이미 점유하고 있는 프로세스에 의해 [WinError 10013] 발생  
[해결] 8001포트로 실행  
[결과확인] Postman에서 GET /health 200 OK 확인 -> DB와의 정상 연결이 확인되었다.

### app/core/settings.py 작성
[문제] 미리 지정하지 않은 embedding 모델이나 reranker 모델을 임의로 채워서 지정하도록 하드코딩됨  
[해결] .env 값만을 지정하고 지정값이 비어있다면 오류를 출력하도록 함  

### app/core/preflight.py 작성
[문제] CUDA 환경 확인 및 DB 연결  
[결과확인]  
```
$ python -c "from pprint import pprint; from app.core.preflight import run_preflight; pprint(run_preflight())"
{'database': {'connection': 'successful',
              'database': 'report_agent_lab',
              'pgvector': {'status': 'ready', 'version': '0.8.7'},
              'read_only': True,
              'server_version': '18.6',
              'status': 'ready'},
 'gpu': {'cuda_available': True,
         'device': 'NVIDIA GeForce RTX 5080 Laptop GPU',
         'device_count': 1,
         'device_id': 0,
         'status': 'ready',
         'tensor_test': 'passed',
         'total_memory_gb': 15.92},
 'status': 'ok'}
```
### app/core/runtime.py 작성
[문제] runtime 객체 및 조립 진입점 필요  
[결과확인]  
```
python -c "from app.core.runtime import build_runtime; runtime = build_runtime(); print(type(runtime).__name__); print('AGENT:', runtime.agent); print('RAG:', runtime.rag); print('RUN_STORE:', runtime.run_store)"
ApplicationRuntime
AGENT: None
RAG: None
RUN_STORE: None
```

## 중간 점검: 002_test

### test.002_test 수행
```
$ python -m test.002_test
OpenAPI: ['/', '/api/v1/agent/ask', '/api/v1/agent/runs/{request_id}', '/api/v1/rag/debug', '/health']
2026-11-27 14:04:56,167 | INFO | httpx | HTTP Request: GET http://127.0.0.1:8001/docs "HTTP/1.1 200 OK"
2026-11-27 14:04:56,177 | INFO | httpx | HTTP Request: GET http://127.0.0.1:8001/openapi.json "HTTP/1.1 200 OK"
2026-11-27 14:04:56,178 | INFO | httpx | HTTP Request: GET http://127.0.0.1:8001/health "HTTP/1.1 200 OK"
HTTP 200 GET /health
{'status': 'not_ready', 'application': 'langchain-report-assistant', 'server': 'ready', 'database': 'not_checked', 'gpu': 'not_checked', 'runtime': 'ready', 'phase': 'initial_skeleton', 'preflight': {'status': 'ok', 'gpu': {'status': 'ready', 'cuda_available': True, 'device_count': 1, 'device': 'NVIDIA GeForce RTX 5080 Laptop GPU', 'device_id': 0, 'total_memory_gb': 15.92, 'tensor_test': 'passed'}, 'database': {'status': 'ready', 'database': 'report_agent_lab', 'server_version': '18.6', 'connection': 'successful', 'read_only': True, 'pgvector': {'status': 'ready', 'version': '0.8.7'}}}, 'components': {'agent': 'not_implemented', 'rag': 'not_implemented', 'run_store': 'not_implemented'}, 'checks': {'preflight': True, 'agent': False, 'rag': False, 'run_store': False}}
Traceback (most recent call last):
  File "<frozen runpy>", line 203, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "C:\workspace\langchain-report-assistant\test\002_test.py", line 28, in <module>
    main()
    ~~~~^^
  File "C:\workspace\langchain-report-assistant\test\002_test.py", line 17, in main
    data = check_response(c.get('/health'), 500, 'NOT_IMPLEMENTED')
  File "C:\workspace\langchain-report-assistant\test\_support.py", line 49, in check_response
    assert response.status_code == expected_status, '예상 HTTP 상태와 다릅니다.'
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 예상 HTTP 상태와 다릅니다.
```
테스트 코드가 기대하는 GET /health 수행 결과와 현재 구현한 FastAPI 서버가 출력한 값이 서로 달라 `AssertionError`가 출력되었다.  
runtime.py의 agent 구현 체크에서 확인되듯 현재 미구현 상태이기 때문에, 코드가 구현되지 않으면 `NOT_IMPLEMENTED`를 기대한다.  

### app/main.py 메소드 응답 처리 수정
- 미구현 차단: HTTP 500 차단
  `error code`: `NOT_IMPLEMENTED`
- 잘못된 입력값: HTTP 422 차단  

```
$ python -m test.002_test
OpenAPI: ['/', '/api/v1/agent/ask', '/api/v1/agent/runs/{request_id}', '/api/v1/rag/debug', '/health']
2026-11-27 14:23:30,218 | INFO | httpx | HTTP Request: GET http://127.0.0.1:8001/docs "HTTP/1.1 200 OK"
2026-11-27 14:23:30,226 | INFO | httpx | HTTP Request: GET http://127.0.0.1:8001/openapi.json "HTTP/1.1 200 OK"
2026-11-27 14:23:30,228 | INFO | httpx | HTTP Request: GET http://127.0.0.1:8001/health "HTTP/1.1 500 Internal Server Error"
HTTP 500 GET /health
{'error': {'code': 'NOT_IMPLEMENTED', 'message': 'Application runtime is not implemented yet.', 'details': {'reason': 'runtime_pending'}}}
2026-11-27 14:23:30,229 | INFO | httpx | HTTP Request: POST http://127.0.0.1:8001/api/v1/agent/ask "HTTP/1.1 422 Unprocessable Content"
HTTP 422 POST /api/v1/agent/ask
{'error': {'code': 'VALIDATION_ERROR', 'message': 'Request validation failed.', 'details': {'errors': [{'type': 'string_too_short', 'loc': ['body', 'question'], 'msg': 'String should have at least 1 character', 'input': '', 'ctx': {'min_length': 1}}]}}}
2026-11-27 14:23:30,230 | INFO | httpx | HTTP Request: POST http://127.0.0.1:8001/api/v1/agent/ask "HTTP/1.1 500 Internal Server Error"
HTTP 500 POST /api/v1/agent/ask
{'error': {'code': 'NOT_IMPLEMENTED', 'message': 'Agent has not been implemented yet.', 'details': {'reason': 'runtime_pending'}}}
[PASS] TEST 002
```
| 경로| 기능| 현재 단계 |
|:--|:--|:--|
|/|	Root |Endpoint	구현|
|/health	|Health Check	|초기 Runtime 차단|
|/api/v1/agent/ask|	Agent 질문 실행	|Agent 미구현|
|/api/v1/agent/runs/{request_id}	|실행 이력 조회	|미구현|
|/api/v1/rag/debug	|RAG 디버깅	|미구현|

`002_test.py`를 통과하며 현재 단계의 미구현 사항들을 조회할 수 있다. 이제 다음 단계로 나아가기 위해 DB 접근이 필요하다.

## 2. PostgreSQL Read-only 접근 구현 [`요구사항 B-03`]

### app/db/connection.py 작성
[문제] repository가 DB에 접근하기 위해 필요하다.
[결과확인]
```
$ python -c "from app.db.connection import check_database_connection; print(check_database_connection())"
{'status': 'ready', 'database': 'report_agent_lab', 'server_version': '18.6', 'read_only': True}
```
`report_agent_lab` 데이터베이스에 정상적으로 연결되었음을 확인했다.

### app/db/repository.py 작성
[문제] 실제 데이터베이스 스키마에 맞춰 작성한다.
[해결] ERD에 제시된 기존 10개 테이블을 PostgreSQL에서 확인하고, 6종의 카테고리 또한 확인한다. 이후 실제 DB 조회가 가능하도록 구현한다.

## 중간 점검: 004_test

### test.004_test 수행
```
$ python -m test.004_test
Traceback (most recent call last):
  File "<frozen runpy>", line 203, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "C:\workspace\langchain-report-assistant\test\004_test.py", line 29, in <module>
    main()
    ~~~~^^
  File "C:\workspace\langchain-report-assistant\test\004_test.py", line 7, in main
    from app.core.settings import load_settings
ImportError: cannot import name 'load_settings' from 'app.core.settings' (C:\workspace\langchain-report-assistant\app\core\settings.py)
```

### app/core/settings.py 수정
[문제] 테스트 코드에서 `from app.core.settings import load_settings`와 같이 `load_settings`를 import하려고 한다.
[해결] settings.py에서 설정을 호출하는 함수명을 `load_settings`로 수정한다.

### test.004_test 재수행
```
$ python -m test.004_test
Traceback (most recent call last):
  File "<frozen runpy>", line 203, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "C:\workspace\langchain-report-assistant\test\004_test.py", line 29, in <module>
    main()
    ~~~~^^
  File "C:\workspace\langchain-report-assistant\test\004_test.py", line 8, in main
    from app.db.connection import Database
  File "C:\workspace\langchain-report-assistant\app\db\connection.py", line 15, in <module>
    from app.core.settings import settings
ImportError: cannot import name 'settings' from 'app.core.settings' (C:\workspace\langchain-report-assistant\app\core\settings.py)
```

### app/db/connection.py 수정
[문제] `connection.py`에서 `load_settings`에 해당하는 객체를 위에서 기존에 다른 이름으로 만들어두었던 함수명으로 import하고 있다.
[해결] 해당 import문을 `load_settings`로 수정한다.

### test.004_test 재수행
```
$ python -m test.004_test
Traceback (most recent call last):
  File "<frozen runpy>", line 203, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "C:\workspace\langchain-report-assistant\test\004_test.py", line 29, in <module>
    main()
    ~~~~^^
  File "C:\workspace\langchain-report-assistant\test\004_test.py", line 8, in main
    from app.db.connection import Database
ImportError: cannot import name 'Database' from 'app.db.connection' (C:\workspace\langchain-report-assistant\app\db\connection.py)
```

### app/db/connection.py 재수정: Database 클래스 구현
[문제] Database 클래스 미구현
[해결] Database 클래스 구현

### app/core/settings.py 수정
[해결] SQLAlchemy가 사용할 `database_url`, `db_timeout_ms` 프로퍼티 추가

### app/services/errors.py 작성
[해결] `connection.py`의 `ServiceError`를 처리

### app/db/repository.py 수정
[해결] SQLAlchemy 사용에 맞게 수정

### app/core/preflight.py 수정
[해결] 설정 객체로 `load_settings` 사용

### [해결] test.004_test 재수행
```
$ python -m test.004_test
{
  "status": "ok",
  "database": "report_agent_lab",
  "gpu": "cuda:0",
  "eligible_vectors": 181,
  "llm_configured": true,
  "llm_live_verified": false,
  "checks": {
    "gpu": {
      "status": "ready",
      "cuda_available": true,
      "device_count": 1,
      "device": "NVIDIA GeForce RTX 5080 Laptop GPU",
      "device_id": 0,
      "device_path": "cuda:0",
      "total_memory_gb": 15.92,
      "tensor_test": "passed"
    },
    "database": {
      "db": "ready",
      "database": "report_agent_lab",
      "pgvector": "0.8.7",
      "categories": [
        "DAILY_WORK",
        "DATA_PROCESSING",
        "EXPERIMENT",
        "MEETING",
        "PROMPT",
        "RESEARCH_PLAN"
      ],
      "eligible_vectors": 181
    }
  }
}
{'status': 'found', 'report_id': 63, 'category_code': 'RESEARCH_PLAN', 'index_status': 'ready', 'revision': 1, 'embedding_fresh': True}
{'status': 'not_found', 'report_id': 999999}
[PASS] TEST 004
```
004_test가 기대하는 결과를 확인할 수 있다. (설정·DB·CUDA Preflight, 정상/미존재 ID 조회)

## 중간 점검: 005_test

### test.005_test 수행
```
$ python -m test.005_test
snapshot tables: 10
[PASS] TEST 005
```
최초 DB의 스냅샷을 저장했다: `outputs/db_before.json`

## 3. E5 Query Embedding [`요구사항 B-04`]

### app/rag/embeddings.py 작성
[해결] query를 E5 모델에 전달하고 CUDA 벡터 생성  
[결과확인]
```
$ python -c "from app.rag.embeddings import QueryEmbedder; e=QueryEmbedder(); v=e.embed_query('실험 결과를 분석해줘'); print(e.get_status()); print('dimension:',len(v)); print('finite:',all(map(__import__('math').isfinite,v)))"
Loading weights: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████| 199/199 [00:00<00:00, 2612.57it/s]
{'loaded': True, 'model': 'intfloat/multilingual-e5-small', 'device': 'cuda:0', 'dimension': 384, 'query_prefix': 'query: ', 'normalized': True}
dimension: 384
finite: True
``` 

## 4. Agent와 Tool 계약 생성 후 DB 조회 경로 연결: Agent·Tool·Validator·Retriever

### app/services/metrics.py 작성
[해결] ask 요청에 대해 예산과 측정 기록을 맡는 Meter 클래스 구현

### app/tools/db_tool.py 작성
[문제] lookup_status 미구현
[해결] lookup_status 함수 구현

### app/services/validator.py 작성
[해결] 사용자 질문과 보고서 ID 검증 

### app/rag/retriever.py 작성
[해결] repository에서 candidate 조회

### app/agent.py 작성
[해결] agent 입력 검증 및 tool 등록
[미구현] 실제 LLM 기반 tool 선택 및 실행

### app/main.py 수정
[해결] import 경로 수정

## 중간 점검: 006_test

### test.006_test 수행
```
$ python -m test.006_test
model tool schema: {'description': '보고서 63 상태', 'properties': {'report_id': {'description': '조회할 보고서 ID', 'exclusiveMinimum': 0, 'title': 'Report Id', 'type': 'integer'}}, 'required': ['report_id'], 'title': 'lookup_status', 'type': 'object'}
message: tool direct-db-1 {'status': 'found', 'report_id': 63, 'category_code': 'RESEARCH_PLAN', 'index_status': 'ready', 'revision': 1, 'embedding_fresh': True}
[PASS] TEST 006
```
정상적으로 DB tool 호출에 성공했다.

```
$ python -m compileall -q app && python -m test.006_test --imports-only && python -m app.main
Agent / Runtime imports OK
[PASS] TEST 006
```
Agent와 runtime 조립을 확인했다.

```
$ python -m test.006_test --http
HTTP 200 GET /health
{'status': 'ok', 'application': 'langchain-report-assistant', 'server': 'ready', 'runtime': 'ready', 'database': 'report_agent_lab', 'gpu': 'cuda:0', 'eligible_vectors': 181, 'llm_configured': True, 'llm_live_verified': False, 'checks': {'gpu': {'status': 'ready', 'cuda_available': True, 'device_count': 1, 'device': 'NVIDIA GeForce RTX 5080 Laptop GPU', 'device_id': 0, 'device_path': 'cuda:0', 'total_memory_gb': 15.92, 'tensor_test': 'passed'}, 'database': {'db': 'ready', 'database': 'report_agent_lab', 'pgvector': '0.8.7', 'categories': ['DAILY_WORK', 'DATA_PROCESSING', 'EXPERIMENT', 'MEETING', 'PROMPT', 'RESEARCH_PLAN'], 'eligible_vectors': 181}}}
Traceback (most recent call last):
  File "<frozen runpy>", line 203, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "C:\workspace\langchain-report-assistant\test\006_test.py", line 58, in <module>
    main()
    ~~~~^^
  File "C:\workspace\langchain-report-assistant\test\006_test.py", line 47, in main
    check_ready_http(c)
    ~~~~~~~~~~~~~~~~^^^
  File "C:\workspace\langchain-report-assistant\test\_support.py", line 57, in check_ready_http
    assert data['db'] == 'ready' and data['database'] == 'report_agent_lab'
           ~~~~^^^^^^
KeyError: 'db'
```
```
Traceback (most recent call last):
  File "<frozen runpy>", line 203, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "C:\workspace\langchain-report-assistant\test\006_test.py", line 58, in <module>
    main()
    ~~~~^^
  File "C:\workspace\langchain-report-assistant\test\006_test.py", line 47, in main
    check_ready_http(c)
    ~~~~~~~~~~~~~~~~^^^
  File "C:\workspace\langchain-report-assistant\test\_support.py", line 59, in check_ready_http
    assert data['llm'] == 'configured' and data['llm_live_verified'] is False
           ~~~~^^^^^^^
KeyError: 'llm'
```
API 호출 후 JSON 응답이 기대하는 결과와 일치하지 않는다. 

### app/core/preflight.py 수정
[해결] `/health`의 JSON 응답이 다음과 같은 구조가 되도록 출력 구조를 수정한다.
```
{
  "status": "ok",
  "db": "ready",
  "database": "report_agent_lab",
  "gpu": "cuda:0",
  "eligible_vectors": 181,
  "llm": "configured",
  "llm_configured": true,
  "llm_live_verified": false,
  "checks": {
    "gpu": {
      "status": "ready",
      "cuda_available": true,
      "device_count": 1,
      "device": "NVIDIA GeForce RTX 5080 Laptop GPU",
      "device_id": 0,
      "device_path": "cuda:0",
      "total_memory_gb": 15.92,
      "tensor_test": "passed"
    },
    "database": {
      "db": "ready",
      "database": "report_agent_lab",
      "pgvector": "0.8.7",
      "eligible_vectors": 181
    }
  }
}
```
위와 같이 `db`와 `llm` 항목이 JSON 응답의 최상위 단계에 존재해야 오류를 해결 할 수 있다.

```
$ python -m test.006_test --http
HTTP 200 GET /health
{'status': 'ok', 'application': 'langchain-report-assistant', 'server': 'ready', 'runtime': 'ready', 'db': 'ready', 'database': 'report_agent_lab', 'gpu': 'cuda:0', 'eligible_vectors': 181, 'llm': 'configured', 'llm_configured': True, 'llm_live_verified': False, 'checks': {'gpu': {'status': 'ready', 'cuda_available': True, 'device_count': 1, 'device': 'NVIDIA GeForce RTX 5080 Laptop GPU', 'device_id': 0, 'device_path': 'cuda:0', 'total_memory_gb': 15.92, 'tensor_test': 'passed'}, 'database': {'db': 'ready', 'database': 'report_agent_lab', 'pgvector': '0.8.7', 'categories': ['DAILY_WORK', 'DATA_PROCESSING', 'EXPERIMENT', 'MEETING', 'PROMPT', 'RESEARCH_PLAN'], 'eligible_vectors': 181}}}
HTTP 422 POST /api/v1/agent/ask
{'error': {'code': 'VALIDATION_ERROR', 'message': 'Request validation failed.', 'details': {'errors': [{'type': 'string_too_short', 'loc': ['body', 'question'], 'msg': 'String should have at least 1 character', 'input': '', 'ctx': {'min_length': 1}}]}}}
[PASS] TEST 006
```
위와 같이 JSON 응답의 각 항목을 성공적으로 읽어오는 것을 확인했다.

### test.006_test 재수행
```
$ python -m test.006_test --http --allow-paid-llm
HTTP 200 GET /health
{'status': 'ok', 'application': 'langchain-report-assistant', 'server': 'ready', 'runtime': 'ready', 'db': 'ready', 'database': 'report_agent_lab', 'gpu': 'cuda:0', 'eligible_vectors': 181, 'llm': 'configured', 'llm_configured': True, 'llm_live_verified': False, 'checks': {'gpu': {'status': 'ready', 'cuda_available': True, 'device_count': 1, 'device': 'NVIDIA GeForce RTX 5080 Laptop GPU', 'device_id': 0, 'device_path': 'cuda:0', 'total_memory_gb': 15.92, 'tensor_test': 'passed'}, 'database': {'db': 'ready', 'database': 'report_agent_lab', 'pgvector': '0.8.7', 'categories': ['DAILY_WORK', 'DATA_PROCESSING', 'EXPERIMENT', 'MEETING', 'PROMPT', 'RESEARCH_PLAN'], 'eligible_vectors': 181}}}
HTTP 422 POST /api/v1/agent/ask
{'error': {'code': 'VALIDATION_ERROR', 'message': 'Request validation failed.', 'details': {'errors': [{'type': 'string_too_short', 'loc': ['body', 'question'], 'msg': 'String should have at least 1 character', 'input': '', 'ctx': {'min_length': 1}}]}}}
HTTP 200 POST /api/v1/agent/ask
{'request_id': 'd49f3be3-21af-4a70-8e8c-20cde7de2f89', 'status': 'error', 'answer': None, 'evidence': [], 'trace': None, 'elapsed_ms': 0.32, 'error': 'Agent execution failed. Check application logs.'}
Traceback (most recent call last):
  File "<frozen runpy>", line 203, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "C:\workspace\langchain-report-assistant\test\006_test.py", line 58, in <module>
    main()
    ~~~~^^
  File "C:\workspace\langchain-report-assistant\test\006_test.py", line 51, in main
    check_completed(data, {'lookup_status'})
    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\workspace\langchain-report-assistant\test\_support.py", line 64, in check_completed
    assert data['status'] == 'completed', '전체 업무가 완료되지 않았습니다.'
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 전체 업무가 완료되지 않았습니다.
```
현재 agent가 LLM을 호출하는 부분이 구현되어 있지 않아 오류가 발생했다.

### app/agent.py 
[수정] ChatOpenAI 이용 실제 LLM 호출, `lookup_status` Tool 연결

```
2026-11-27 17:37:14,068 | INFO | httpx2 | HTTP Request: POST https://api.openai.com/v1/responses "HTTP/1.1 400 Bad Request"
2026-11-27 17:37:14,076 | ERROR | app.main | Agent execution failed | request_id=bf81f6e7-86ea-47be-8595-339a13157a38
Traceback (most recent call last):
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\langchain_openai\chat_models\base.py", line 2347, in _agenerate
    await self.root_async_client.responses.with_raw_response.create(
        **payload
    )
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\openai\_legacy_response.py", line 382, in wrapped
    return cast(LegacyAPIResponse[R], await func(*args, **kwargs))
                                      ^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\openai\resources\responses\responses.py", line 3388, in create
    return await self._post(
           ^^^^^^^^^^^^^^^^^
    ...<52 lines>...
    )
    ^
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\openai\_base_client.py", line 2085, in post
    return await self.request(cast_to, opts, stream=stream, stream_cls=stream_cls)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\openai\_base_client.py", line 1870, in request
    raise self._make_status_error_from_response(err.response) from None
openai.BadRequestError: Error code: 400 - Unsupported parameter: 'temperature' is not supported with this model.

The above exception was the direct cause of the following exception:

Traceback (most recent call last):
  File "C:\workspace\langchain-report-assistant\app\main.py", line 409, in ask_agent
    result = await resolve(agent.ainvoke(agent_input))
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\workspace\langchain-report-assistant\app\main.py", line 223, in resolve
    return await value
           ^^^^^^^^^^^
  File "C:\workspace\langchain-report-assistant\app\agent.py", line 348, in ainvoke
    return await asyncio.wait_for(
           ^^^^^^^^^^^^^^^^^^^^^^^
    ...<2 lines>...
    )
    ^
  File "C:\Users\ins19\AppData\Local\Programs\Python\Python313\Lib\asyncio\tasks.py", line 514, in wait_for
    return await fut
           ^^^^^^^^^
  File "C:\workspace\langchain-report-assistant\app\agent.py", line 271, in _run
    response = await current_llm.ainvoke(messages)
               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\langchain_core\runnables\base.py", line 6020, in ainvoke
    return await self.bound.ainvoke(
           ^^^^^^^^^^^^^^^^^^^^^^^^^
    ...<3 lines>...
    )
    ^
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\langchain_core\language_models\chat_models.py", line 563, in ainvoke
    llm_result = await self.agenerate_prompt(
                 ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    ...<8 lines>...
    )
    ^
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\langchain_core\language_models\chat_models.py", line 1952, in agenerate_prompt
    return await self.agenerate(
           ^^^^^^^^^^^^^^^^^^^^^
        prompt_messages, stop=stop, callbacks=callbacks, **kwargs
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    )
    ^
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\langchain_core\language_models\chat_models.py", line 1910, in agenerate
    raise exceptions[0]
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\langchain_core\language_models\chat_models.py", line 2251, in _agenerate_with_cache
    result = await self._agenerate(
             ^^^^^^^^^^^^^^^^^^^^^^
        messages, stop=stop, run_manager=run_manager, **kwargs
        ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    )
    ^
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\langchain_openai\chat_models\base.py", line 2379, in _agenerate
    _handle_openai_bad_request(e)
    ~~~~~~~~~~~~~~~~~~~~~~~~~~^^^
  File "C:\workspace\langchain-report-assistant\.venv\Lib\site-packages\langchain_openai\chat_models\base.py", line 742, in _handle_openai_bad_request
    raise OpenAIInvalidRequestError(
        message=e.message, response=e.response, body=e.body
    ) from e
langchain_openai.chat_models.base.OpenAIInvalidRequestError: Error code: 400 - Unsupported parameter: 'temperature' is not supported with this model.
```
`openai.BadRequestError: Error code: 400
Unsupported parameter: 'temperature' is not supported with this model.`   
위 메시지로부터 모델이 `temperature`를 지원하지 않아 HTTP 400 오류가 발생했음을 알 수 있다.

### app/agent.py 재수정
[해결] `temperature` 파라미터 제외  

### app/main.py 수정
[해결] 응답 JSON에 `validation`과 `tool_trace` 필드 추가
[결과확인]
```
$ python -m test.006_test --http --allow-paid-llm
HTTP 200 GET /health
{'status': 'ok', 'application': 'langchain-report-assistant', 'server': 'ready', 'runtime': 'ready', 'db': 'ready', 'database': 'report_agent_lab', 'gpu': 'cuda:0', 'eligible_vectors': 181, 'llm': 'configured', 'llm_configured': True, 'llm_live_verified': False, 'checks': {'gpu': {'status': 'ready', 'cuda_available': True, 'device_count': 1, 'device': 'NVIDIA GeForce RTX 5080 Laptop GPU', 'device_id': 0, 'device_path': 'cuda:0', 'total_memory_gb': 15.92, 'tensor_test': 'passed'}, 'database': {'db': 'ready', 'database': 'report_agent_lab', 'pgvector': '0.8.7', 'categories': ['DAILY_WORK', 'DATA_PROCESSING', 'EXPERIMENT', 'MEETING', 'PROMPT', 'RESEARCH_PLAN'], 'eligible_vectors': 181}}}
HTTP 422 POST /api/v1/agent/ask
{'error': {'code': 'VALIDATION_ERROR', 'message': 'Request validation failed.', 'details': {'errors': [{'type': 'string_too_short', 'loc': ['body', 'question'], 'msg': 'String should have at least 1 character', 'input': '', 'ctx': {'min_length': 1}}]}}}
HTTP 200 POST /api/v1/agent/ask
{'request_id': 'e62583ce-85e4-4c40-b3f0-5403fcb71927', 'status': 'completed', 'answer': '보고서 63의 현재 인덱싱 상태는 **ready**이며, revision은 **1**입니다.', 'evidence': [], 'trace': {'model_calls': 2, 'tool_calls': [{'name': 'lookup_status', 'tool_call_id': 'call_54da410b12784823b99c95f70fbe4019', 'status': 'completed'}], 'tool_call_count': 1}, 'validation': {'citations_match_context': True, 'required_tools_observed': True}, 'tool_trace': [{'tool': 'lookup_status', 'status': 'found'}], 'elapsed_ms': 4472.01, 'error': None}
[PASS] TEST 006
```
실제 LLM을 호출하고 `lookup_status` tool을 호출하는 것에 성공했다.
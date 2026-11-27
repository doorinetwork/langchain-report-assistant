# LangChain report assistant 구현 프로젝트: 요구사항에서 시스템 설계와 구현까지

## 초기 설정 [`요구사항 B-01, B-02`]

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

## 중간점검: 002_test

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

`002_test.py`를 통과하며 현재 단계의 미구현 사항들을 조회할 수 있다.

## PostgreSQL Read-only 접근 구현 [`요구사항 B-03`]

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

## 중간점검: 004_test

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

## 중간점검: 005_test

### test.005_test 수행
```
$ python -m test.005_test
snapshot tables: 10
[PASS] TEST 005
```
최초 DB의 스냅샷을 저장했다: `outputs/db_before.json`

## E5 Query Embedding [`요구사항 B-04`]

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

## Agent와 Tool 계약 생성 후 DB 조회 경로 연결: Agent·Tool·Validator·Retriever

### 
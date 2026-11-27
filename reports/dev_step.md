# LangChain report assistant 구현 프로젝트: 요구사항에서 시스템 설계와 구현까지

## 초기 설정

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

`002_test.py`를 통과하며 현재 단계에서 위의 미구현 사항들을 확인할 수 있다.


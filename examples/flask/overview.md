# Repository overview: flask

- Commit: `2c1b30d0503cfb064f1cb252e6614a06915a362a`
- Generated: 2026-12-16T17:56:16.688807Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## Extracted from the repository

> Flask is a lightweight \[WSGI\] web application framework. It is designed to make getting started quick and easy, with the ability to scale up to complex applications. It began as a simple wrapper around \[Werkzeug\] and \[Jinja\], and has become one of the most popular Python web application frameworks. (`README.md:5-9@2c1b30d0503cfb064f1cb252e6614a06915a362a`)

### Languages

| Language | Tier | Files | LOC | Share |
|---|---|---|---|---|
| python | deep | 83 | 13762 | 52.9% |
| restructuredtext | basic | 78 | 10953 | 42.1% |
| html | basic | 20 | 326 | 1.2% |
| toml | basic | 5 | 320 | 1.2% |
| yaml | basic | 7 | 197 | 0.8% |
| markdown | basic | 6 | 117 | 0.4% |
| css | basic | 2 | 110 | 0.4% |
| text | basic | 9 | 82 | 0.3% |
| gitignore | basic | 3 | 36 | 0.1% |
| batch | basic | 1 | 27 | 0.1% |
| sql | basic | 2 | 24 | 0.1% |
| json | basic | 2 | 21 | 0.1% |
| makefile | basic | 1 | 16 | 0.1% |
| ini | basic | 1 | 11 | 0.0% |
| shell | basic | 1 | 7 | 0.0% |
| env | basic | 1 | 4 | 0.0% |

### Frameworks

- Click (cli, `>=8.1.3`) (`pyproject.toml:25@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- Celery (queue) (`examples/celery/pyproject.toml:2@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- pytest (testing) (`examples/javascript/pyproject.toml:15@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/tutorial/pyproject.toml:17@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- Flask (web) (`examples/celery/pyproject.toml:2@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/javascript/pyproject.toml:9@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/tutorial/pyproject.toml:2@2c1b30d0503cfb064f1cb252e6614a06915a362a`)

### Major modules

- `src/flask`: 26 files, layer hint other, PageRank 0.5919
- `docs`: 30 files, layer hint other, PageRank 0.0562
- `examples/tutorial`: 22 files, layer hint other, PageRank 0.0505
- `docs/patterns`: 25 files, layer hint other, PageRank 0.0469
- `tests/test_apps`: 22 files, layer hint tests, PageRank 0.0439
- `tests`: 23 files, layer hint tests, PageRank 0.0431
- `docs/tutorial`: 15 files, layer hint other, PageRank 0.0281
- `examples/javascript`: 12 files, layer hint other, PageRank 0.0280
- `.`: 12 files, layer hint other, PageRank 0.0225
- `docs/deploying`: 11 files, layer hint other, PageRank 0.0206

### Important files

- `src/flask/__init__.py`: high PageRank (\#1); imported by 51 files
- `src/flask/globals.py`: high PageRank (\#2); imported by 17 files
- `src/flask/wrappers.py`: high PageRank (\#3); imported by 10 files
- `src/flask/app.py`: high PageRank (\#4); imported by 7 files
- `src/flask/helpers.py`: high PageRank (\#5); imported by 9 files
- `src/flask/sansio/app.py`: high PageRank (\#6); imported by 7 files
- `src/flask/json/__init__.py`: high PageRank (\#7); imported by 5 files
- `src/flask/signals.py`: high PageRank (\#8); imported by 5 files
- `src/flask/ctx.py`: high PageRank (\#9); imported by 4 files
- `src/flask/sessions.py`: high PageRank (\#10); imported by 6 files
- `src/flask/cli.py`: static entry-point candidate; imported by 6 files
- `examples/celery/src/task_app/__init__.py`: defines 1 endpoint; imported by 2 files
- `examples/celery/src/task_app/views.py`: defines 4 endpoints
- `examples/javascript/js_example/views.py`: defines 3 endpoints; imported by 1 file
- `examples/tutorial/flaskr/__init__.py`: defines 1 endpoint; imported by 2 files

### Entry points

- project\_script: `flask` (`pyproject.toml:84@2c1b30d0503cfb064f1cb252e6614a06915a362a`) · declared value `flask.cli:main`
- python\_main: `flask.cli (__main__)` (`src/flask/cli.py:1134@2c1b30d0503cfb064f1cb252e6614a06915a362a`) · indexed target `src/flask/cli.py:1134@2c1b30d0503cfb064f1cb252e6614a06915a362a`

### Endpoints

- `GET /` (flask) handled by `examples.celery.src.task_app.create_app.index` (`examples/celery/src/task_app/__init__.py:19@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /result/<id>` (flask) handled by `examples.celery.src.task_app.views.result` (`examples/celery/src/task_app/views.py:10@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /add` (flask) handled by `examples.celery.src.task_app.views.add` (`examples/celery/src/task_app/views.py:21@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /block` (flask) handled by `examples.celery.src.task_app.views.block` (`examples/celery/src/task_app/views.py:29@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /process` (flask) handled by `examples.celery.src.task_app.views.process` (`examples/celery/src/task_app/views.py:35@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `examples.javascript.js_example.views.index` (`examples/javascript/js_example/views.py:8@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<any(xhr, jquery, fetch):js>` (flask) handled by `examples.javascript.js_example.views.index` (`examples/javascript/js_example/views.py:9@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /add` (flask) handled by `examples.javascript.js_example.views.add` (`examples/javascript/js_example/views.py:14@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /hello` (flask) handled by `examples.tutorial.flaskr.create_app.hello` (`examples/tutorial/flaskr/__init__.py:29@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /register` (flask) handled by `examples.tutorial.flaskr.auth.register` (`examples/tutorial/flaskr/auth.py:46@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /register` (flask) handled by `examples.tutorial.flaskr.auth.register` (`examples/tutorial/flaskr/auth.py:46@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /login` (flask) handled by `examples.tutorial.flaskr.auth.login` (`examples/tutorial/flaskr/auth.py:84@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /login` (flask) handled by `examples.tutorial.flaskr.auth.login` (`examples/tutorial/flaskr/auth.py:84@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /logout` (flask) handled by `examples.tutorial.flaskr.auth.logout` (`examples/tutorial/flaskr/auth.py:112@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `examples.tutorial.flaskr.blog.index` (`examples/tutorial/flaskr/blog.py:16@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /create` (flask) handled by `examples.tutorial.flaskr.blog.create` (`examples/tutorial/flaskr/blog.py:60@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /create` (flask) handled by `examples.tutorial.flaskr.blog.create` (`examples/tutorial/flaskr/blog.py:60@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<int:id>/update` (flask) handled by `examples.tutorial.flaskr.blog.update` (`examples/tutorial/flaskr/blog.py:86@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /<int:id>/update` (flask) handled by `examples.tutorial.flaskr.blog.update` (`examples/tutorial/flaskr/blog.py:86@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /<int:id>/delete` (flask) handled by `examples.tutorial.flaskr.blog.delete` (`examples/tutorial/flaskr/blog.py:113@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_appctx.test_basic_url_generation.index` (`tests/test_appctx.py:12@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_appctx.test_app_tearing_down_with_handled_exception_by_app_handler.index` (`tests/test_appctx.py:99@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_appctx.test_app_tearing_down_with_unhandled_exception.index` (`tests/test_appctx.py:121@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_appctx.test_context_refcounts.index` (`tests/test_appctx.py:178@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_apps.blueprintapp.apps.admin.index` (`tests/test_apps/blueprintapp/apps/admin/__init__.py:13@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /index2` (flask) handled by `tests.test_apps.blueprintapp.apps.admin.index2` (`tests/test_apps/blueprintapp/apps/admin/__init__.py:18@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_apps.blueprintapp.apps.frontend.index` (`tests/test_apps/blueprintapp/apps/frontend/__init__.py:7@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /missing` (flask) handled by `tests.test_apps.blueprintapp.apps.frontend.missing_template` (`tests/test_apps/blueprintapp/apps/frontend/__init__.py:12@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_apps.helloworld.hello.hello` (`tests/test_apps/helloworld/hello.py:6@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_async._async_app.index` (`tests/test_async.py:44@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /` (flask) handled by `tests.test_async._async_app.index` (`tests/test_async.py:44@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /home` (flask) handled by `tests.test_async._async_app.index` (`tests/test_async.py:45@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /home` (flask) handled by `tests.test_async._async_app.index` (`tests/test_async.py:45@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /error` (flask) handled by `tests.test_async._async_app.error` (`tests/test_async.py:54@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_async._async_app.bp_index` (`tests/test_async.py:60@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /` (flask) handled by `tests.test_async._async_app.bp_index` (`tests/test_async.py:60@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /error` (flask) handled by `tests.test_async._async_app.bp_error` (`tests/test_async.py:69@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_async.test_async_before_after_request.index` (`tests/test_async.py:105@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_async.test_async_before_after_request.bp_index` (`tests/test_async.py:122@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_options_work.index` (`tests/test_basic.py:31@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /` (flask) handled by `tests.test_basic.test_options_work.index` (`tests/test_basic.py:31@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_options_on_multiple_rules.index` (`tests/test_basic.py:41@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /` (flask) handled by `tests.test_basic.test_options_on_multiple_rules.index` (`tests/test_basic.py:41@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `PUT /` (flask) handled by `tests.test_basic.test_options_on_multiple_rules.index_put` (`tests/test_basic.py:45@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_request_dispatching.index` (`tests/test_basic.py:130@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /more` (flask) handled by `tests.test_basic.test_request_dispatching.more` (`tests/test_basic.py:134@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /more` (flask) handled by `tests.test_basic.test_request_dispatching.more` (`tests/test_basic.py:134@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /set` (flask) handled by `tests.test_basic.test_session.set` (`tests/test_basic.py:235@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /get` (flask) handled by `tests.test_basic.test_session.get` (`tests/test_basic.py:244@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_session_path.index` (`tests/test_basic.py:260@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_session_using_application_root.index` (`tests/test_basic.py:282@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_session_using_session_settings.index` (`tests/test_basic.py:303@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /clear` (flask) handled by `tests.test_basic.test_session_using_session_settings.clear` (`tests/test_basic.py:308@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_session_using_samesite_attribute.index` (`tests/test_basic.py:335@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /` (flask) handled by `tests.test_basic.test_session_secret_key_fallbacks.set_session` (`tests/test_basic.py:375@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_session_secret_key_fallbacks.get_session` (`tests/test_basic.py:380@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_session_expiration.index` (`tests/test_basic.py:405@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /test` (flask) handled by `tests.test_basic.test_session_expiration.test` (`tests/test_basic.py:411@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_session_stored_last.dump_session_contents` (`tests/test_basic.py:440@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_session_special_types.dump_session_contents` (`tests/test_basic.py:452@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bump` (flask) handled by `tests.test_basic.test_session_cookie_setting.bump` (`tests/test_basic.py:482@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /read` (flask) handled by `tests.test_basic.test_session_cookie_setting.read` (`tests/test_basic.py:488@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /set` (flask) handled by `tests.test_basic.test_session_vary_cookie.set_session` (`tests/test_basic.py:521@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /get` (flask) handled by `tests.test_basic.test_session_vary_cookie.get` (`tests/test_basic.py:526@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /getitem` (flask) handled by `tests.test_basic.test_session_vary_cookie.getitem` (`tests/test_basic.py:530@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /setdefault` (flask) handled by `tests.test_basic.test_session_vary_cookie.setdefault` (`tests/test_basic.py:534@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /clear` (flask) handled by `tests.test_basic.test_session_vary_cookie.clear` (`tests/test_basic.py:538@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /vary-cookie-header-set` (flask) handled by `tests.test_basic.test_session_vary_cookie.vary_cookie_header_set` (`tests/test_basic.py:543@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /vary-header-set` (flask) handled by `tests.test_basic.test_session_vary_cookie.vary_header_set` (`tests/test_basic.py:550@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /no-vary-header` (flask) handled by `tests.test_basic.test_session_vary_cookie.no_vary_header` (`tests/test_basic.py:557@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /login` (flask) handled by `tests.test_basic.test_session_refresh_vary.login` (`tests/test_basic.py:582@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /ignored` (flask) handled by `tests.test_basic.test_session_refresh_vary.ignored` (`tests/test_basic.py:588@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_extended_flashing.index` (`tests/test_basic.py:614@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /test/` (flask) handled by `tests.test_basic.test_extended_flashing.test` (`tests/test_basic.py:621@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /test_with_categories/` (flask) handled by `tests.test_basic.test_extended_flashing.test_with_categories` (`tests/test_basic.py:631@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /test_filter/` (flask) handled by `tests.test_basic.test_extended_flashing.test_filter` (`tests/test_basic.py:642@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /test_filters/` (flask) handled by `tests.test_basic.test_extended_flashing.test_filters` (`tests/test_basic.py:650@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /test_filters_without_returning_categories/` (flask) handled by `tests.test_basic.test_extended_flashing.test_filters2` (`tests/test_basic.py:661@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_request_processing.index` (`tests/test_basic.py:701@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_request_preprocessing_early_return.index` (`tests/test_basic.py:730@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_after_request_processing.index` (`tests/test_basic.py:741@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_teardown_request_handler.root` (`tests/test_basic.py:763@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_teardown_request_handler_debug_mode.root` (`tests/test_basic.py:781@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_teardown_request_handler_error.fails` (`tests/test_basic.py:819@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_before_after_request_order.index` (`tests/test_basic.py:858@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_error_handling.index` (`tests/test_basic.py:882@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /error` (flask) handled by `tests.test_basic.test_error_handling.error` (`tests/test_basic.py:886@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /forbidden` (flask) handled by `tests.test_basic.test_error_handling.error2` (`tests/test_basic.py:890@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_error_handling_processing.broken_func` (`tests/test_basic.py:912@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_baseexception_error_handling.broken_func` (`tests/test_basic.py:929@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_user_error_handling.index` (`tests/test_basic.py:960@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /1` (flask) handled by `tests.test_basic.test_http_error_subclass_handling.index1` (`tests/test_basic.py:982@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /2` (flask) handled by `tests.test_basic.test_http_error_subclass_handling.index2` (`tests/test_basic.py:986@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /3` (flask) handled by `tests.test_basic.test_http_error_subclass_handling.index3` (`tests/test_basic.py:990@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /E1` (flask) handled by `tests.test_basic.test_errorhandler_precedence.raise_e1` (`tests/test_basic.py:1017@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /E3` (flask) handled by `tests.test_basic.test_errorhandler_precedence.raise_e3` (`tests/test_basic.py:1021@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /key` (flask) handled by `tests.test_basic.test_trap_bad_request_key_error.fail` (`tests/test_basic.py:1040@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /abort` (flask) handled by `tests.test_basic.test_trap_bad_request_key_error.allow_abort` (`tests/test_basic.py:1044@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /fail` (flask) handled by `tests.test_basic.test_trapping_of_all_http_exceptions.fail` (`tests/test_basic.py:1070@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_error_handler_after_processor_error.index` (`tests/test_basic.py:1093@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /fail` (flask) handled by `tests.test_basic.test_enctype_debug_helper.index` (`tests/test_basic.py:1112@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /text` (flask) handled by `tests.test_basic.test_response_types.from_text` (`tests/test_basic.py:1123@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bytes` (flask) handled by `tests.test_basic.test_response_types.from_bytes` (`tests/test_basic.py:1127@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /full_tuple` (flask) handled by `tests.test_basic.test_response_types.from_full_tuple` (`tests/test_basic.py:1131@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /text_headers` (flask) handled by `tests.test_basic.test_response_types.from_text_headers` (`tests/test_basic.py:1139@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /text_status` (flask) handled by `tests.test_basic.test_response_types.from_text_status` (`tests/test_basic.py:1143@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /response_headers` (flask) handled by `tests.test_basic.test_response_types.from_response_headers` (`tests/test_basic.py:1147@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /response_status` (flask) handled by `tests.test_basic.test_response_types.from_response_status` (`tests/test_basic.py:1156@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /wsgi` (flask) handled by `tests.test_basic.test_response_types.from_wsgi` (`tests/test_basic.py:1160@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /dict` (flask) handled by `tests.test_basic.test_response_types.from_dict` (`tests/test_basic.py:1164@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /list` (flask) handled by `tests.test_basic.test_response_types.from_list` (`tests/test_basic.py:1168@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /none` (flask) handled by `tests.test_basic.test_response_type_errors.from_none` (`tests/test_basic.py:1220@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /small_tuple` (flask) handled by `tests.test_basic.test_response_type_errors.from_small_tuple` (`tests/test_basic.py:1224@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /large_tuple` (flask) handled by `tests.test_basic.test_response_type_errors.from_large_tuple` (`tests/test_basic.py:1228@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bad_type` (flask) handled by `tests.test_basic.test_response_type_errors.from_bad_type` (`tests/test_basic.py:1232@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bad_wsgi` (flask) handled by `tests.test_basic.test_response_type_errors.from_bad_wsgi` (`tests/test_basic.py:1236@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /hello/<name>` (flask) handled by `tests.test_basic.test_url_generation.hello` (`tests/test_basic.py:1340@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<path:path>` (flask) handled by `tests.test_basic.test_static_folder_with_ending_slash.catch_all` (`tests/test_basic.py:1460@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_server_name_matching.index` (`tests/test_basic.py:1517@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_server_name_matching.index` (`tests/test_basic.py:1518@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_server_name_subdomain.index` (`tests/test_basic.py:1540@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_server_name_subdomain.subdomain` (`tests/test_basic.py:1544@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_exception_propagation.index` (`tests/test_basic.py:1585@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<lang_code>/` (flask) handled by `tests.test_basic.test_url_processors.index` (`tests/test_basic.py:1628@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<lang_code>/about` (flask) handled by `tests.test_basic.test_url_processors.about` (`tests/test_basic.py:1632@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /foo` (flask) handled by `tests.test_basic.test_url_processors.something_else` (`tests/test_basic.py:1636@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<page>` (flask) handled by `tests.test_basic.test_inject_blueprint_url_defaults.view` (`tests/test_basic.py:1652@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /киртест` (flask) handled by `tests.test_basic.test_nonascii_pathinfo.index` (`tests/test_basic.py:1670@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_no_setup_after_first_request.index` (`tests/test_basic.py:1681@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /user/` (flask) handled by `tests.test_basic.test_routing_redirect_debugging.user` (`tests/test_basic.py:1696@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /user/` (flask) handled by `tests.test_basic.test_routing_redirect_debugging.user` (`tests/test_basic.py:1696@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /foo/` (flask) handled by `tests.test_basic.test_route_decorator_custom_endpoint.foo` (`tests/test_basic.py:1716@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bar/` (flask) handled by `tests.test_basic.test_route_decorator_custom_endpoint.for_bar` (`tests/test_basic.py:1720@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bar/123` (flask) handled by `tests.test_basic.test_route_decorator_custom_endpoint.for_bar_foo` (`tests/test_basic.py:1724@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_subdomain_basic_support.normal_index` (`tests/test_basic.py:1759@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_subdomain_basic_support.test_index` (`tests/test_basic.py:1763@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_subdomain_matching.index` (`tests/test_basic.py:1779@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_subdomain_matching_with_ports.index` (`tests/test_basic.py:1792@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_subdomain_matching_other_name.index` (`tests/test_basic.py:1806@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_multi_route_rules.index` (`tests/test_basic.py:1825@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<test>/` (flask) handled by `tests.test_basic.test_multi_route_rules.index` (`tests/test_basic.py:1826@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_basic.test_max_cookie_size.index` (`tests/test_basic.py:1914@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /frontend-no` (flask) handled by `tests.test_blueprints.test_blueprint_specific_error_handling.frontend_no` (`tests/test_blueprints.py:17@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /backend-no` (flask) handled by `tests.test_blueprints.test_blueprint_specific_error_handling.backend_no` (`tests/test_blueprints.py:25@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /what-is-a-sideend` (flask) handled by `tests.test_blueprints.test_blueprint_specific_error_handling.sideend_no` (`tests/test_blueprints.py:29@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /decorator` (flask) handled by `tests.test_blueprints.test_blueprint_specific_user_error_handling.blue_deco_test` (`tests/test_blueprints.py:66@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /function` (flask) handled by `tests.test_blueprints.test_blueprint_specific_user_error_handling.blue_func_test` (`tests/test_blueprints.py:70@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /forbidden` (flask) handled by `tests.test_blueprints.test_blueprint_app_error_handling.app_forbidden` (`tests/test_blueprints.py:87@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /nope` (flask) handled by `tests.test_blueprints.test_blueprint_app_error_handling.bp_forbidden` (`tests/test_blueprints.py:93@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /foo` (flask) handled by `tests.test_blueprints.test_blueprint_url_defaults.foo` (`tests/test_blueprints.py:134@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bar` (flask) handled by `tests.test_blueprints.test_blueprint_url_defaults.bar` (`tests/test_blueprints.py:138@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_blueprint_url_processors.index` (`tests/test_blueprints.py:162@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /about` (flask) handled by `tests.test_blueprints.test_blueprint_url_processors.about` (`tests/test_blueprints.py:166@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_dotted_names_from_app.app_index` (`tests/test_blueprints.py:267@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /test/` (flask) handled by `tests.test_blueprints.test_dotted_names_from_app.index` (`tests/test_blueprints.py:271@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_empty_url_defaults.something` (`tests/test_blueprints.py:284@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /page/<int:page>` (flask) handled by `tests.test_blueprints.test_empty_url_defaults.something` (`tests/test_blueprints.py:285@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /foo` (flask) handled by `tests.test_blueprints.test_route_decorator_custom_endpoint.foo` (`tests/test_blueprints.py:298@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bar` (flask) handled by `tests.test_blueprints.test_route_decorator_custom_endpoint.foo_bar` (`tests/test_blueprints.py:302@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bar/123` (flask) handled by `tests.test_blueprints.test_route_decorator_custom_endpoint.foo_bar_foo` (`tests/test_blueprints.py:306@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bar/foo` (flask) handled by `tests.test_blueprints.test_route_decorator_custom_endpoint.bar_foo` (`tests/test_blueprints.py:310@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_route_decorator_custom_endpoint.index` (`tests/test_blueprints.py:316@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_template_filter_with_template.index` (`tests/test_blueprints.py:423@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_template_filter_after_route_with_template.index` (`tests/test_blueprints.py:432@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_add_template_filter_with_template.index` (`tests/test_blueprints.py:456@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_template_filter_with_name_and_template.index` (`tests/test_blueprints.py:473@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_add_template_filter_with_name_and_template.index` (`tests/test_blueprints.py:490@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_template_test_with_template.index` (`tests/test_blueprints.py:559@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_template_test_after_route_with_template.index` (`tests/test_blueprints.py:568@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_add_template_test_with_template.index` (`tests/test_blueprints.py:592@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_template_test_with_name_and_template.index` (`tests/test_blueprints.py:609@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_add_template_test_with_name_and_template.index` (`tests/test_blueprints.py:626@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bp` (flask) handled by `tests.test_blueprints.test_context_processing.bp_page` (`tests/test_blueprints.py:654@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_context_processing.app_page` (`tests/test_blueprints.py:658@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bp` (flask) handled by `tests.test_blueprints.test_request_processing.bp_endpoint` (`tests/test_blueprints.py:715@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_app_request_processing.bp_endpoint` (`tests/test_blueprints.py:748@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<lang_code>/` (flask) handled by `tests.test_blueprints.test_app_url_processors.index` (`tests/test_blueprints.py:779@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<lang_code>/about` (flask) handled by `tests.test_blueprints.test_app_url_processors.about` (`tests/test_blueprints.py:783@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_nested_blueprint.parent_index` (`tests/test_blueprints.py:802@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /no` (flask) handled by `tests.test_blueprints.test_nested_blueprint.parent_no` (`tests/test_blueprints.py:806@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_nested_blueprint.child_index` (`tests/test_blueprints.py:810@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /no` (flask) handled by `tests.test_blueprints.test_nested_blueprint.child_no` (`tests/test_blueprints.py:814@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_nested_blueprint.grandchild_index` (`tests/test_blueprints.py:822@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /no` (flask) handled by `tests.test_blueprints.test_nested_blueprint.grandchild_no` (`tests/test_blueprints.py:826@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /a` (flask) handled by `tests.test_blueprints.test_nested_callback_order.a` (`tests/test_blueprints.py:906@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /b` (flask) handled by `tests.test_blueprints.test_nested_callback_order.b` (`tests/test_blueprints.py:910@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_nesting_url_prefixes.index` (`tests/test_blueprints.py:942@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /child/` (flask) handled by `tests.test_blueprints.test_nesting_subdomains.index` (`tests/test_blueprints.py:961@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_child_and_parent_subdomain.index` (`tests/test_blueprints.py:980@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_blueprint_renaming.index` (`tests/test_blueprints.py:1021@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /error` (flask) handled by `tests.test_blueprints.test_blueprint_renaming.error` (`tests/test_blueprints.py:1025@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_blueprints.test_blueprint_renaming.index2` (`tests/test_blueprints.py:1033@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<list:args>` (flask) handled by `tests.test_converters.test_custom_converters.index` (`tests/test_converters.py:19@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<ctx:name>` (flask) handled by `tests.test_converters.test_context_available.index` (`tests/test_converters.py:38@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_helpers.TestUrlFor.test_url_for_with_anchor.index` (`tests/test_helpers.py:104@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_helpers.TestUrlFor.test_url_for_with_scheme.index` (`tests/test_helpers.py:111@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_helpers.TestUrlFor.test_url_for_with_alternating_schemes.index` (`tests/test_helpers.py:132@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<self>` (flask) handled by `tests.test_helpers.TestUrlFor.test_url_for_with_self.index` (`tests/test_helpers.py:165@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_helpers.TestStreaming.test_streaming_with_context.index` (`tests/test_helpers.py:238@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_helpers.TestStreaming.test_streaming_with_context_as_decorator.index` (`tests/test_helpers.py:251@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_helpers.TestStreaming.test_streaming_with_context_and_custom_close.index` (`tests/test_helpers.py:282@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_helpers.TestStreaming.test_stream_keeps_session.index` (`tests/test_helpers.py:296@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_helpers.TestStreaming.test_async_view.index` (`tests/test_helpers.py:310@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /json` (flask) handled by `tests.test_json.test_bad_request_debug_message.post_json` (`tests/test_json.py:19@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /json` (flask) handled by `tests.test_json.test_json_bad_requests.return_json` (`tests/test_json.py:31@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /json` (flask) handled by `tests.test_json.test_json_custom_mimetypes.return_json` (`tests/test_json.py:40@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /kw` (flask) handled by `tests.test_json.test_jsonify_dicts.return_kwargs` (`tests/test_json.py:91@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /dict` (flask) handled by `tests.test_json.test_jsonify_dicts.return_dict` (`tests/test_json.py:95@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /args_unpack` (flask) handled by `tests.test_json.test_jsonify_arrays.return_args_unpack` (`tests/test_json.py:119@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /array` (flask) handled by `tests.test_json.test_jsonify_arrays.return_array` (`tests/test_json.py:123@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_json.test_jsonify_datetime.index` (`tests/test_json.py:137@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /add` (flask) handled by `tests.test_json.test_json_attr.add` (`tests/test_json.py:197@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /` (flask) handled by `tests.test_json.test_json_customization.index` (`tests/test_json.py:248@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_json.test_json_key_sorting.index` (`tests/test_json.py:275@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_logging.test_wsgi_errors_stream.index` (`tests/test_logging.py:55@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_logging.test_log_view_exception.index` (`tests/test_logging.py:87@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_regression.test_aborting.index` (`tests/test_regression.py:12@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /test` (flask) handled by `tests.test_regression.test_aborting.test` (`tests/test_regression.py:16@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_reqctx.test_proper_test_request_context.index` (`tests/test_reqctx.py:66@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_reqctx.test_proper_test_request_context.sub` (`tests/test_reqctx.py:70@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_reqctx.test_context_binding.index` (`tests/test_reqctx.py:108@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /meh` (flask) handled by `tests.test_reqctx.test_context_binding.meh` (`tests/test_reqctx.py:112@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_reqctx.test_manual_context_binding.index` (`tests/test_reqctx.py:136@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_reqctx.TestGreenletContextCopying.test_greenlet_context_copying.index` (`tests/test_reqctx.py:153@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_reqctx.TestGreenletContextCopying.test_greenlet_context_copying_api.index` (`tests/test_reqctx.py:182@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_reqctx.test_session_error_pops_context.index` (`tests/test_reqctx.py:218@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /set` (flask) handled by `tests.test_reqctx.test_session_dynamic_cookie_name.set` (`tests/test_reqctx.py:245@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /get` (flask) handled by `tests.test_reqctx.test_session_dynamic_cookie_name.get` (`tests/test_reqctx.py:250@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /set_dynamic_cookie` (flask) handled by `tests.test_reqctx.test_session_dynamic_cookie_name.set_dynamic_cookie` (`tests/test_reqctx.py:255@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /get_dynamic_cookie` (flask) handled by `tests.test_reqctx.test_session_dynamic_cookie_name.get_dynamic_cookie` (`tests/test_reqctx.py:260@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_reqctx.test_environ_for_valid_idna_completes.index` (`tests/test_reqctx.py:299@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_reqctx.test_normal_environ_completes.index` (`tests/test_reqctx.py:320@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /` (flask) handled by `tests.test_request.test_max_content_length.index` (`tests/test_request.py:12@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_request.test_trusted_hosts_config.index` (`tests/test_request.py:60@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_session_interface.test_open_session_with_endpoint.index` (`tests/test_session_interface.py:23@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_signals.test_template_rendered.index` (`tests/test_signals.py:5@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_signals.test_before_render_template.index` (`tests/test_signals.py:28@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_signals.test_request_signals.index` (`tests/test_signals.py:71@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_signals.test_request_exception_signal.index` (`tests/test_signals.py:99@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_signals.test_appcontext_signals.index` (`tests/test_signals.py:124@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_signals.test_flash_signal.index` (`tests/test_signals.py:140@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_signals.test_appcontext_tearing_down_signal.index` (`tests/test_signals.py:170@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_subclassing.test_suppressed_exception_logging.index` (`tests/test_subclassing.py:14@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_context_processing.index` (`tests/test_templating.py:16@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_original_win.index` (`tests/test_templating.py:25@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_simple_stream.index` (`tests/test_templating.py:34@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_standard_context.index` (`tests/test_templating.py:54@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_escaping.index` (`tests/test_templating.py:74@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_no_escaping.index` (`tests/test_templating.py:94@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_template_filter_with_template.index` (`tests/test_templating.py:168@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_add_template_filter_with_template.index` (`tests/test_templating.py:182@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_template_filter_with_name_and_template.index` (`tests/test_templating.py:195@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_add_template_filter_with_name_and_template.index` (`tests/test_templating.py:209@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_template_test_with_template.index` (`tests/test_templating.py:262@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_add_template_test_with_template.index` (`tests/test_templating.py:276@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_template_test_with_name_and_template.index` (`tests/test_templating.py:289@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_add_template_test_with_name_and_template.index` (`tests/test_templating.py:303@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_custom_template_loader.index` (`tests/test_templating.py:333@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_templating.test_iterable_loader.index` (`tests/test_templating.py:347@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_testing.test_environ_defaults_from_config.index` (`tests/test_testing.py:19@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_testing.test_environ_defaults.index` (`tests/test_testing.py:31@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_testing.test_environ_base_default.index` (`tests/test_testing.py:43@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_testing.test_environ_base_modified.index` (`tests/test_testing.py:58@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /index` (flask) handled by `tests.test_testing.test_client_open_environ.index` (`tests/test_testing.py:74@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_testing.test_specify_url_scheme.index` (`tests/test_testing.py:91@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_testing.test_blueprint_with_subdomain.index` (`tests/test_testing.py:125@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /redirect` (flask) handled by `tests.test_testing.test_redirect_session.index` (`tests/test_testing.py:142@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /target` (flask) handled by `tests.test_testing.test_redirect_session.get_session` (`tests/test_testing.py:147@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_testing.test_session_transactions.index` (`tests/test_testing.py:159@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_testing.test_test_client_context_binding.index` (`tests/test_testing.py:204@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /other` (flask) handled by `tests.test_testing.test_test_client_context_binding.other` (`tests/test_testing.py:209@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /action` (flask) handled by `tests.test_testing.test_full_url_request.action` (`tests/test_testing.py:241@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /echo` (flask) handled by `tests.test_testing.test_json_request_and_response.echo` (`tests/test_testing.py:253@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `POST /hello` (flask) handled by `tests.test_testing.test_client_json_no_app_context.hello` (`tests/test_testing.py:272@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_testing.test_subdomain.view` (`tests/test_testing.py:296@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /<company_id>` (flask) handled by `tests.test_testing.test_nosubdomain.view` (`tests/test_testing.py:313@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /` (flask) handled by `tests.test_testing.test_client_pop_all_preserved.index` (`tests/test_testing.py:372@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /custom` (flask) handled by `tests.test_user_error_handler.test_error_handler_no_match.custom_test` (`tests/test_user_error_handler.py:43@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /keyerror` (flask) handled by `tests.test_user_error_handler.test_error_handler_no_match.key_error` (`tests/test_user_error_handler.py:47@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /abort` (flask) handled by `tests.test_user_error_handler.test_error_handler_no_match.do_abort` (`tests/test_user_error_handler.py:51@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /parent` (flask) handled by `tests.test_user_error_handler.test_error_handler_subclass.parent_test` (`tests/test_user_error_handler.py:81@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /child-unregistered` (flask) handled by `tests.test_user_error_handler.test_error_handler_subclass.unregistered_test` (`tests/test_user_error_handler.py:85@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /child-registered` (flask) handled by `tests.test_user_error_handler.test_error_handler_subclass.registered_test` (`tests/test_user_error_handler.py:89@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /forbidden` (flask) handled by `tests.test_user_error_handler.test_error_handler_http_subclass.forbidden_test` (`tests/test_user_error_handler.py:117@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /forbidden-registered` (flask) handled by `tests.test_user_error_handler.test_error_handler_http_subclass.registered_test` (`tests/test_user_error_handler.py:121@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /forbidden-unregistered` (flask) handled by `tests.test_user_error_handler.test_error_handler_http_subclass.unregistered_test` (`tests/test_user_error_handler.py:125@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /error` (flask) handled by `tests.test_user_error_handler.test_error_handler_blueprint.bp_test` (`tests/test_user_error_handler.py:143@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /error` (flask) handled by `tests.test_user_error_handler.test_error_handler_blueprint.app_test` (`tests/test_user_error_handler.py:151@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /undefined` (flask) handled by `tests.test_user_error_handler.test_default_error_handler.bp_registered_test` (`tests/test_user_error_handler.py:177@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /forbidden` (flask) handled by `tests.test_user_error_handler.test_default_error_handler.bp_forbidden_test` (`tests/test_user_error_handler.py:181@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /forbidden` (flask) handled by `tests.test_user_error_handler.test_default_error_handler.forbidden` (`tests/test_user_error_handler.py:198@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /slash/` (flask) handled by `tests.test_user_error_handler.test_default_error_handler.slash` (`tests/test_user_error_handler.py:202@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /custom` (flask) handled by `tests.test_user_error_handler.TestGenericHandlers.app.do_custom` (`tests/test_user_error_handler.py:225@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /error` (flask) handled by `tests.test_user_error_handler.TestGenericHandlers.app.do_error` (`tests/test_user_error_handler.py:229@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /abort` (flask) handled by `tests.test_user_error_handler.TestGenericHandlers.app.do_abort` (`tests/test_user_error_handler.py:233@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /raise` (flask) handled by `tests.test_user_error_handler.TestGenericHandlers.app.do_raise` (`tests/test_user_error_handler.py:237@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /str` (flask) handled by `tests.type_check.typing_route.hello_str` (`tests/type_check/typing_route.py:16@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /bytes` (flask) handled by `tests.type_check.typing_route.hello_bytes` (`tests/type_check/typing_route.py:21@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /json` (flask) handled by `tests.type_check.typing_route.hello_json` (`tests/type_check/typing_route.py:26@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /json/dict` (flask) handled by `tests.type_check.typing_route.hello_json_dict` (`tests/type_check/typing_route.py:31@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /json/dict` (flask) handled by `tests.type_check.typing_route.hello_json_list` (`tests/type_check/typing_route.py:36@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /typed-dict` (flask) handled by `tests.type_check.typing_route.typed_dict` (`tests/type_check/typing_route.py:45@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /generator` (flask) handled by `tests.type_check.typing_route.hello_generator` (`tests/type_check/typing_route.py:50@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /generator-expression` (flask) handled by `tests.type_check.typing_route.hello_generator_expression` (`tests/type_check/typing_route.py:59@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /iterator` (flask) handled by `tests.type_check.typing_route.hello_iterator` (`tests/type_check/typing_route.py:64@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /status` (flask) handled by `tests.type_check.typing_route.tuple_status` (`tests/type_check/typing_route.py:69@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /status/<int:code>` (flask) handled by `tests.type_check.typing_route.tuple_status` (`tests/type_check/typing_route.py:70@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /status-enum` (flask) handled by `tests.type_check.typing_route.tuple_status_enum` (`tests/type_check/typing_route.py:75@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /headers` (flask) handled by `tests.type_check.typing_route.tuple_headers` (`tests/type_check/typing_route.py:80@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /template` (flask) handled by `tests.type_check.typing_route.return_template` (`tests/type_check/typing_route.py:85@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /template/<name>` (flask) handled by `tests.type_check.typing_route.return_template` (`tests/type_check/typing_route.py:86@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /template` (flask) handled by `tests.type_check.typing_route.return_template_stream` (`tests/type_check/typing_route.py:91@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `GET /async` (flask) handled by `tests.type_check.typing_route.async_route` (`tests/type_check/typing_route.py:96@2c1b30d0503cfb064f1cb252e6614a06915a362a`)

### External dependencies

- `werkzeug` (pypi, `>=3.1.0`): imported by 27 file(s) (`examples/tutorial/flaskr/auth.py:11@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/tutorial/flaskr/auth.py:12@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/tutorial/flaskr/blog.py:8@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `pytest` (pypi): imported by 23 file(s) (`examples/javascript/pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/javascript/tests/conftest.py:1@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/javascript/tests/test_js_example.py:1@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `click` (pypi, `>=8.1.3`): imported by 7 file(s) (`examples/tutorial/flaskr/db.py:4@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/app.py:14@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `_typeshed` (pypi): imported by 5 file(s) (`src/flask/app.py:58@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/app.py:59@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/cli.py:30@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `jinja2` (pypi, `>=3.1.2`): imported by 5 file(s) (`pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/debughelpers.py:5@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/sansio/scaffold.py:11@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `markupsafe` (pypi, `>=2.1.1`): imported by 4 file(s) (`pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/json/tag.py:52@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `tests/test_basic.py:14@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `celery` (pypi, queue): imported by 3 file(s) (`examples/celery/pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/celery/src/task_app/__init__.py:1@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/celery/src/task_app/__init__.py:2@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `_pytest` (pypi): imported by 2 file(s) (`tests/conftest.py:5@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `tests/test_cli.py:14@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `dotenv` (pypi): imported by 2 file(s) (`src/flask/cli.py:497@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/cli.py:741@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `tests/test_cli.py:523@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `typing_extensions` (pypi): imported by 2 file(s) (`src/flask/config.py:12@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/sessions.py:17@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `asgiref` (pypi, `>=3.2`): imported by 1 file(s) (`pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/app.py:995@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `blinker` (pypi, `>=1.9.0`): imported by 1 file(s) (`pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/signals.py:3@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `config_module_app` (pypi): imported by 1 file(s) (`tests/test_instance_config.py:25@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `config_package_app` (pypi): imported by 1 file(s) (`tests/test_instance_config.py:41@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `cryptography` (pypi): imported by 1 file(s) (`src/flask/cli.py:818@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `docutils` (pypi): imported by 1 file(s) (`docs/conf.py:91@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `docs/conf.py:92@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `greenlet` (pypi): imported by 1 file(s) (`tests/test_reqctx.py:11@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `importlib_metadata` (pypi): imported by 1 file(s) (`src/flask/cli.py:610@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `installed_package` (pypi): imported by 1 file(s) (`tests/test_instance_config.py:92@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `itsdangerous` (pypi, `>=2.2.0`): imported by 1 file(s) (`pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/sessions.py:10@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `src/flask/sessions.py:11@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `namespace` (pypi): imported by 1 file(s) (`tests/test_instance_config.py:60@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `packaging` (pypi): imported by 1 file(s) (`docs/conf.py:1@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `pallets_sphinx_themes` (pypi): imported by 1 file(s) (`docs/conf.py:2@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `docs/conf.py:3@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `site_app` (pypi): imported by 1 file(s) (`tests/test_instance_config.py:73@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `site_package` (pypi): imported by 1 file(s) (`tests/test_instance_config.py:107@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `flask` (pypi): imported by 0 file(s) (`examples/celery/pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/javascript/pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`, `examples/tutorial/pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `importlib-metadata` (pypi, `>=3.6.0`): imported by 0 file(s) (`pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`)
- `python-dotenv` (pypi): imported by 0 file(s) (`pyproject.toml@2c1b30d0503cfb064f1cb252e6614a06915a362a`)

### Tests and configuration

- Test directories: `examples/javascript/tests`, `examples/tutorial/tests`, `tests`
- Config files: `.devcontainer/devcontainer.json`, `.devcontainer/on-create-command.sh`, `.editorconfig`, `.github/workflows/lock.yaml`, `.github/workflows/pre-commit.yaml`, `.github/workflows/publish.yaml`, `.github/workflows/tests.yaml`, `.pre-commit-config.yaml`, `docs/Makefile`, `examples/celery/pyproject.toml`, `examples/celery/requirements.txt`, `examples/javascript/pyproject.toml`, `examples/tutorial/pyproject.toml`, `pyproject.toml`, `uv.lock`

### Import cycles

- 19 files: `src/flask/__init__.py`, `src/flask/app.py`, `src/flask/blueprints.py`, `src/flask/cli.py`, `src/flask/config.py`, `src/flask/ctx.py`, `src/flask/globals.py`, `src/flask/helpers.py`
- 2 files: `examples/javascript/js_example/__init__.py`, `examples/javascript/js_example/views.py`

### Where to start reading

1. `src/flask/cli.py`: Static entry-point candidate
1. `examples/tutorial/flaskr/__init__.py`: Static entry-point candidate
1. `examples/javascript/js_example/views.py`: Static entry-point candidate
1. `examples/celery/src/task_app/__init__.py`: Static entry-point candidate
1. `examples/tutorial/flaskr/auth.py`: Static entry-point candidate

## AI interpretation (inferred, not extracted)

_AI interpretation not generated yet (exports include AI content only when it is already cached)._

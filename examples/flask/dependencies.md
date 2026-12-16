# Dependency data: flask

- Commit: `2c1b30d0503cfb064f1cb252e6614a06915a362a`
- Generated: 2026-12-16T17:56:19.978988Z by CodeAtlas 0.1.0
- Static analysis shows structure, not runtime behaviour.

## File dependency graph (top 30 files by PageRank)

Solid arrows are confirmed imports, dotted arrows inferred ones.

```mermaid
graph LR
  n0["src/flask/__init__.py"]
  n1["src/flask/globals.py"]
  n2["src/flask/wrappers.py"]
  n3["src/flask/app.py"]
  n4["src/flask/helpers.py"]
  n5["src/flask/sansio/app.py"]
  n6["src/flask/json/__init__.py"]
  n7["src/flask/signals.py"]
  n8["src/flask/ctx.py"]
  n9["src/flask/sessions.py"]
  n10["src/flask/templating.py"]
  n11["src/flask/typing.py"]
  n12["src/flask/json/provider.py"]
  n13["src/flask/sansio/scaffold.py"]
  n14["src/flask/config.py"]
  n15["src/flask/cli.py"]
  n16["src/flask/json/tag.py"]
  n17["src/flask/blueprints.py"]
  n18["src/flask/testing.py"]
  n19["examples/tutorial/flaskr/db.py"]
  n20["src/flask/logging.py"]
  n21["src/flask/sansio/blueprints.py"]
  n22["examples/javascript/js_example/__init__.py"]
  n23["src/flask/views.py"]
  n24["examples/tutorial/flaskr/__init__.py"]
  n25["examples/javascript/js_example/views.py"]
  n26["examples/celery/src/task_app/__init__.py"]
  n27["tests/test_apps/helloworld/hello.py"]
  n28["examples/celery/src/task_app/tasks.py"]
  n29["examples/tutorial/flaskr/auth.py"]
  n26 --> n0
  n22 --> n22
  n22 --> n25
  n22 --> n0
  n25 --> n22
  n25 --> n0
  n24 --> n0
  n29 --> n19
  n29 --> n0
  n19 --> n0
  n0 --> n0
  n0 --> n3
  n0 --> n17
  n0 --> n14
  n0 --> n8
  n0 --> n1
  n0 --> n4
  n0 --> n6
  n0 --> n7
  n0 --> n10
  n0 --> n2
  n3 --> n0
  n3 --> n15
  n3 --> n8
  n3 --> n1
  n3 --> n4
  n3 --> n5
  n3 --> n13
  n3 --> n9
  n3 --> n7
  n3 --> n10
  n3 --> n18
  n3 --> n11
  n3 --> n2
  n17 --> n15
  n17 --> n1
  n17 --> n4
  n17 --> n21
  n17 --> n13
  n17 --> n2
  n15 --> n3
  n15 --> n1
  n15 --> n4
  n14 --> n5
  n8 --> n0
  n8 --> n3
  n8 --> n1
  n8 --> n9
  n8 --> n7
  n8 --> n11
  n8 --> n2
  n1 --> n3
  n1 --> n8
  n1 --> n9
  n1 --> n2
  n4 --> n1
  n4 --> n7
  n4 --> n2
  n6 --> n1
  n6 --> n12
  n6 --> n2
  n12 --> n5
  n16 --> n6
  n20 --> n1
  n20 --> n5
  n5 --> n0
  n5 --> n14
  n5 --> n8
  n5 --> n4
  n5 --> n12
  n5 --> n20
  n5 --> n21
  n5 --> n13
  n5 --> n10
  n5 --> n18
  n5 --> n11
  n21 --> n0
  n21 --> n5
  n21 --> n13
  n21 --> n11
  n13 --> n0
  n13 --> n4
  n13 --> n10
  n13 --> n11
  n9 --> n3
  n9 --> n16
  n9 --> n2
  n10 --> n3
  n10 --> n1
  n10 --> n4
  n10 --> n5
  n10 --> n13
  n10 --> n7
  n18 --> n3
  n18 --> n15
  n18 --> n9
  n23 --> n0
  n23 --> n1
  n23 --> n11
  n2 --> n0
  n2 --> n1
  n2 --> n4
  n2 --> n6
  n27 --> n0
```

## All files

| File | Imports | Imported by | PageRank |
|---|---|---|---|
| `.devcontainer/devcontainer.json` | 0 | 0 | 0.0019 |
| `.devcontainer/on-create-command.sh` | 0 | 0 | 0.0019 |
| `.editorconfig` | 0 | 0 | 0.0019 |
| `.github/ISSUE_TEMPLATE/bug-report.md` | 0 | 0 | 0.0019 |
| `.github/ISSUE_TEMPLATE/config.yml` | 0 | 0 | 0.0019 |
| `.github/ISSUE_TEMPLATE/feature-request.md` | 0 | 0 | 0.0019 |
| `.github/pull_request_template.md` | 0 | 0 | 0.0019 |
| `.github/workflows/lock.yaml` | 0 | 0 | 0.0019 |
| `.github/workflows/pre-commit.yaml` | 0 | 0 | 0.0019 |
| `.github/workflows/publish.yaml` | 0 | 0 | 0.0019 |
| `.github/workflows/tests.yaml` | 0 | 0 | 0.0019 |
| `.gitignore` | 0 | 0 | 0.0019 |
| `.pre-commit-config.yaml` | 0 | 0 | 0.0019 |
| `.readthedocs.yaml` | 0 | 0 | 0.0019 |
| `CHANGES.rst` | 0 | 0 | 0.0019 |
| `LICENSE.txt` | 0 | 0 | 0.0019 |
| `README.md` | 0 | 0 | 0.0019 |
| `docs/Makefile` | 0 | 0 | 0.0019 |
| `docs/_static/debugger.png` | 0 | 0 | 0.0019 |
| `docs/_static/flask-icon.svg` | 0 | 0 | 0.0019 |
| `docs/_static/flask-logo.svg` | 0 | 0 | 0.0019 |
| `docs/_static/flask-name.svg` | 0 | 0 | 0.0019 |
| `docs/_static/pycharm-run-config.png` | 0 | 0 | 0.0019 |
| `docs/api.rst` | 0 | 0 | 0.0019 |
| `docs/appcontext.rst` | 0 | 0 | 0.0019 |
| `docs/async-await.rst` | 0 | 0 | 0.0019 |
| `docs/blueprints.rst` | 0 | 0 | 0.0019 |
| `docs/changes.rst` | 0 | 0 | 0.0019 |
| `docs/cli.rst` | 0 | 0 | 0.0019 |
| `docs/conf.py` | 2 | 0 | 0.0019 |
| `docs/config.rst` | 0 | 0 | 0.0019 |
| `docs/contributing.rst` | 0 | 0 | 0.0019 |
| `docs/debugging.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/apache-httpd.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/asgi.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/eventlet.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/gevent.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/gunicorn.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/index.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/mod_wsgi.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/nginx.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/proxy_fix.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/uwsgi.rst` | 0 | 0 | 0.0019 |
| `docs/deploying/waitress.rst` | 0 | 0 | 0.0019 |
| `docs/design.rst` | 0 | 0 | 0.0019 |
| `docs/errorhandling.rst` | 0 | 0 | 0.0019 |
| `docs/extensiondev.rst` | 0 | 0 | 0.0019 |
| `docs/extensions.rst` | 0 | 0 | 0.0019 |
| `docs/index.rst` | 0 | 0 | 0.0019 |
| `docs/installation.rst` | 0 | 0 | 0.0019 |
| `docs/license.rst` | 0 | 0 | 0.0019 |
| `docs/lifecycle.rst` | 0 | 0 | 0.0019 |
| `docs/logging.rst` | 0 | 0 | 0.0019 |
| `docs/make.bat` | 0 | 0 | 0.0019 |
| `docs/patterns/appdispatch.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/appfactories.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/caching.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/celery.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/deferredcallbacks.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/favicon.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/fileuploads.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/flashing.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/index.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/javascript.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/jquery.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/lazyloading.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/methodoverrides.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/mongoengine.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/packages.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/requestchecksum.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/singlepageapplications.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/sqlalchemy.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/sqlite3.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/streaming.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/subclassing.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/templateinheritance.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/urlprocessors.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/viewdecorators.rst` | 0 | 0 | 0.0019 |
| `docs/patterns/wtforms.rst` | 0 | 0 | 0.0019 |
| `docs/quickstart.rst` | 0 | 0 | 0.0019 |
| `docs/reqcontext.rst` | 0 | 0 | 0.0019 |
| `docs/server.rst` | 0 | 0 | 0.0019 |
| `docs/shell.rst` | 0 | 0 | 0.0019 |
| `docs/signals.rst` | 0 | 0 | 0.0019 |
| `docs/templating.rst` | 0 | 0 | 0.0019 |
| `docs/testing.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/blog.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/database.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/deploy.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/factory.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/flaskr_edit.png` | 0 | 0 | 0.0019 |
| `docs/tutorial/flaskr_index.png` | 0 | 0 | 0.0019 |
| `docs/tutorial/flaskr_login.png` | 0 | 0 | 0.0019 |
| `docs/tutorial/index.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/install.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/layout.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/next.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/static.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/templates.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/tests.rst` | 0 | 0 | 0.0019 |
| `docs/tutorial/views.rst` | 0 | 0 | 0.0019 |
| `docs/views.rst` | 0 | 0 | 0.0019 |
| `docs/web-security.rst` | 0 | 0 | 0.0019 |
| `examples/celery/README.md` | 0 | 0 | 0.0019 |
| `examples/celery/make_celery.py` | 1 | 0 | 0.0019 |
| `examples/celery/pyproject.toml` | 0 | 0 | 0.0019 |
| `examples/celery/requirements.txt` | 0 | 0 | 0.0019 |
| `examples/celery/src/task_app/__init__.py` | 2 | 2 | 0.0040 |
| `examples/celery/src/task_app/tasks.py` | 2 | 1 | 0.0024 |
| `examples/celery/src/task_app/templates/index.html` | 0 | 0 | 0.0019 |
| `examples/celery/src/task_app/views.py` | 4 | 0 | 0.0019 |
| `examples/javascript/.gitignore` | 0 | 0 | 0.0019 |
| `examples/javascript/LICENSE.txt` | 0 | 0 | 0.0019 |
| `examples/javascript/README.rst` | 0 | 0 | 0.0019 |
| `examples/javascript/js_example/__init__.py` | 3 | 3 | 0.0052 |
| `examples/javascript/js_example/templates/base.html` | 0 | 0 | 0.0019 |
| `examples/javascript/js_example/templates/fetch.html` | 0 | 0 | 0.0019 |
| `examples/javascript/js_example/templates/jquery.html` | 0 | 0 | 0.0019 |
| `examples/javascript/js_example/templates/xhr.html` | 0 | 0 | 0.0019 |
| `examples/javascript/js_example/views.py` | 2 | 1 | 0.0041 |
| `examples/javascript/pyproject.toml` | 0 | 0 | 0.0019 |
| `examples/javascript/tests/conftest.py` | 2 | 0 | 0.0019 |
| `examples/javascript/tests/test_js_example.py` | 2 | 0 | 0.0019 |
| `examples/tutorial/.gitignore` | 0 | 0 | 0.0019 |
| `examples/tutorial/LICENSE.txt` | 0 | 0 | 0.0019 |
| `examples/tutorial/README.rst` | 0 | 0 | 0.0019 |
| `examples/tutorial/flaskr/__init__.py` | 2 | 2 | 0.0043 |
| `examples/tutorial/flaskr/auth.py` | 4 | 1 | 0.0024 |
| `examples/tutorial/flaskr/blog.py` | 4 | 0 | 0.0019 |
| `examples/tutorial/flaskr/db.py` | 4 | 6 | 0.0082 |
| `examples/tutorial/flaskr/schema.sql` | 0 | 0 | 0.0019 |
| `examples/tutorial/flaskr/static/style.css` | 0 | 0 | 0.0019 |
| `examples/tutorial/flaskr/templates/auth/login.html` | 0 | 0 | 0.0019 |
| `examples/tutorial/flaskr/templates/auth/register.html` | 0 | 0 | 0.0019 |
| `examples/tutorial/flaskr/templates/base.html` | 0 | 0 | 0.0019 |
| `examples/tutorial/flaskr/templates/blog/create.html` | 0 | 0 | 0.0019 |
| `examples/tutorial/flaskr/templates/blog/index.html` | 0 | 0 | 0.0019 |
| `examples/tutorial/flaskr/templates/blog/update.html` | 0 | 0 | 0.0019 |
| `examples/tutorial/pyproject.toml` | 0 | 0 | 0.0019 |
| `examples/tutorial/tests/conftest.py` | 5 | 0 | 0.0019 |
| `examples/tutorial/tests/data.sql` | 0 | 0 | 0.0019 |
| `examples/tutorial/tests/test_auth.py` | 3 | 0 | 0.0019 |
| `examples/tutorial/tests/test_blog.py` | 2 | 0 | 0.0019 |
| `examples/tutorial/tests/test_db.py` | 3 | 0 | 0.0019 |
| `examples/tutorial/tests/test_factory.py` | 1 | 0 | 0.0019 |
| `pyproject.toml` | 0 | 0 | 0.0019 |
| `src/flask/__init__.py` | 13 | 52 | 0.0960 |
| `src/flask/__main__.py` | 1 | 0 | 0.0019 |
| `src/flask/app.py` | 27 | 7 | 0.0424 |
| `src/flask/blueprints.py` | 10 | 2 | 0.0103 |
| `src/flask/cli.py` | 21 | 6 | 0.0112 |
| `src/flask/config.py` | 9 | 2 | 0.0127 |
| `src/flask/ctx.py` | 15 | 4 | 0.0290 |
| `src/flask/debughelpers.py` | 9 | 0 | 0.0019 |
| `src/flask/globals.py` | 8 | 17 | 0.0637 |
| `src/flask/helpers.py` | 11 | 9 | 0.0389 |
| `src/flask/json/__init__.py` | 6 | 5 | 0.0325 |
| `src/flask/json/provider.py` | 10 | 3 | 0.0143 |
| `src/flask/json/tag.py` | 8 | 2 | 0.0106 |
| `src/flask/logging.py` | 7 | 2 | 0.0061 |
| `src/flask/py.typed` | 0 | 0 | 0.0019 |
| `src/flask/sansio/README.md` | 0 | 0 | 0.0019 |
| `src/flask/sansio/app.py` | 19 | 7 | 0.0344 |
| `src/flask/sansio/blueprints.py` | 9 | 2 | 0.0060 |
| `src/flask/sansio/scaffold.py` | 15 | 6 | 0.0130 |
| `src/flask/sessions.py` | 11 | 6 | 0.0251 |
| `src/flask/signals.py` | 2 | 5 | 0.0300 |
| `src/flask/templating.py` | 9 | 5 | 0.0186 |
| `src/flask/testing.py` | 13 | 4 | 0.0084 |
| `src/flask/typing.py` | 5 | 6 | 0.0162 |
| `src/flask/views.py` | 5 | 3 | 0.0047 |
| `src/flask/wrappers.py` | 7 | 10 | 0.0594 |
| `tests/conftest.py` | 6 | 0 | 0.0019 |
| `tests/static/config.json` | 0 | 0 | 0.0019 |
| `tests/static/config.toml` | 0 | 0 | 0.0019 |
| `tests/static/index.html` | 0 | 0 | 0.0019 |
| `tests/templates/_macro.html` | 0 | 0 | 0.0019 |
| `tests/templates/context_template.html` | 0 | 0 | 0.0019 |
| `tests/templates/escaping_template.html` | 0 | 0 | 0.0019 |
| `tests/templates/mail.txt` | 0 | 0 | 0.0019 |
| `tests/templates/nested/nested.txt` | 0 | 0 | 0.0019 |
| `tests/templates/non_escaping_template.txt` | 0 | 0 | 0.0019 |
| `tests/templates/simple_template.html` | 0 | 0 | 0.0019 |
| `tests/templates/template_filter.html` | 0 | 0 | 0.0019 |
| `tests/templates/template_test.html` | 0 | 0 | 0.0019 |
| `tests/test_appctx.py` | 3 | 0 | 0.0019 |
| `tests/test_apps/.env` | 0 | 0 | 0.0019 |
| `tests/test_apps/.flaskenv` | 0 | 0 | 0.0019 |
| `tests/test_apps/blueprintapp/__init__.py` | 3 | 0 | 0.0019 |
| `tests/test_apps/blueprintapp/apps/__init__.py` | 0 | 0 | 0.0019 |
| `tests/test_apps/blueprintapp/apps/admin/__init__.py` | 1 | 1 | 0.0024 |
| `tests/test_apps/blueprintapp/apps/admin/static/css/test.css` | 0 | 0 | 0.0019 |
| `tests/test_apps/blueprintapp/apps/admin/static/test.txt` | 0 | 0 | 0.0019 |
| `tests/test_apps/blueprintapp/apps/admin/templates/admin/index.html` | 0 | 0 | 0.0019 |
| `tests/test_apps/blueprintapp/apps/frontend/__init__.py` | 1 | 1 | 0.0024 |
| `tests/test_apps/blueprintapp/apps/frontend/templates/frontend/index.html` | 0 | 0 | 0.0019 |
| `tests/test_apps/cliapp/__init__.py` | 0 | 0 | 0.0019 |
| `tests/test_apps/cliapp/app.py` | 1 | 0 | 0.0019 |
| `tests/test_apps/cliapp/factory.py` | 1 | 0 | 0.0019 |
| `tests/test_apps/cliapp/importerrorapp.py` | 1 | 0 | 0.0019 |
| `tests/test_apps/cliapp/inner1/__init__.py` | 1 | 0 | 0.0019 |
| `tests/test_apps/cliapp/inner1/inner2/__init__.py` | 0 | 0 | 0.0019 |
| `tests/test_apps/cliapp/inner1/inner2/flask.py` | 1 | 0 | 0.0019 |
| `tests/test_apps/cliapp/message.txt` | 0 | 0 | 0.0019 |
| `tests/test_apps/cliapp/multiapp.py` | 1 | 0 | 0.0019 |
| `tests/test_apps/helloworld/hello.py` | 1 | 1 | 0.0035 |
| `tests/test_apps/helloworld/wsgi.py` | 1 | 0 | 0.0019 |
| `tests/test_apps/subdomaintestmodule/__init__.py` | 1 | 0 | 0.0019 |
| `tests/test_apps/subdomaintestmodule/static/hello.txt` | 0 | 0 | 0.0019 |
| `tests/test_async.py` | 4 | 0 | 0.0019 |
| `tests/test_basic.py` | 13 | 0 | 0.0019 |
| `tests/test_blueprints.py` | 4 | 0 | 0.0019 |
| `tests/test_cli.py` | 13 | 0 | 0.0019 |
| `tests/test_config.py` | 4 | 0 | 0.0019 |
| `tests/test_converters.py` | 2 | 0 | 0.0019 |
| `tests/test_helpers.py` | 6 | 0 | 0.0019 |
| `tests/test_instance_config.py` | 3 | 0 | 0.0019 |
| `tests/test_json.py` | 9 | 0 | 0.0019 |
| `tests/test_json_tag.py` | 5 | 0 | 0.0019 |
| `tests/test_logging.py` | 5 | 0 | 0.0019 |
| `tests/test_regression.py` | 1 | 0 | 0.0019 |
| `tests/test_reqctx.py` | 6 | 0 | 0.0019 |
| `tests/test_request.py` | 3 | 0 | 0.0019 |
| `tests/test_session_interface.py` | 3 | 0 | 0.0019 |
| `tests/test_signals.py` | 1 | 0 | 0.0019 |
| `tests/test_subclassing.py` | 2 | 0 | 0.0019 |
| `tests/test_templating.py` | 6 | 0 | 0.0019 |
| `tests/test_testing.py` | 8 | 0 | 0.0019 |
| `tests/test_user_error_handler.py` | 3 | 0 | 0.0019 |
| `tests/test_views.py` | 3 | 0 | 0.0019 |
| `tests/type_check/typing_app_decorators.py` | 2 | 0 | 0.0019 |
| `tests/type_check/typing_error_handler.py` | 4 | 0 | 0.0019 |
| `tests/type_check/typing_route.py` | 7 | 0 | 0.0019 |
| `uv.lock` | 0 | 0 | 0.0019 |

## External packages

- `__future__`
- `_pytest`
- `_typeshed`
- `asgiref`
- `ast`
- `asyncio`
- `base64`
- `blinker`
- `celery`
- `click`
- `code`
- `codecs`
- `collections`
- `config_module_app`
- `config_package_app`
- `contextlib`
- `contextvars`
- `copy`
- `cryptography`
- `dataclasses`
- `datetime`
- `decimal`
- `docutils`
- `dotenv`
- `errno`
- `flask`
- `functools`
- `gc`
- `greenlet`
- `hashlib`
- `http`
- `importlib`
- `importlib-metadata`
- `importlib_metadata`
- `inspect`
- `installed_package`
- `io`
- `itertools`
- `itsdangerous`
- `jinja2`
- `json`
- `logging`
- `markupsafe`
- `namespace`
- `operator`
- `os`
- `packaging`
- `pallets_sphinx_themes`
- `pathlib`
- `platform`
- `pytest`
- `python-dotenv`
- `re`
- `readline`
- `rlcompleter`
- `site_app`
- `site_package`
- `sqlite3`
- `ssl`
- `sys`
- `tempfile`
- `time`
- `traceback`
- `types`
- `typing`
- `typing_extensions`
- `urllib`
- `uuid`
- `warnings`
- `weakref`
- `werkzeug`

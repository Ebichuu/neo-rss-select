"""Run inside an isolated Neo image; never register or enable the plugin."""
import importlib.util
import pathlib
import sys
import tempfile
import os

if os.environ.get('RSSSELECT_ISOLATED_SMOKE')!='1':
    raise SystemExit('Refused: set RSSSELECT_ISOLATED_SMOKE=1 only in a disposable offline Neo container')

source=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '/src/plugins.v2/rssselect')
name='rssselect_smoke'
spec=importlib.util.spec_from_file_location(name,source/'__init__.py',submodule_search_locations=[str(source)])
assert spec is not None and spec.loader is not None
# Only use an ephemeral fresh database supplied by the isolated test container.
from app.db import Base, Engine
import app.db.models  # register the target version's actual model schema
Base.metadata.create_all(Engine)
plugin_module=importlib.util.module_from_spec(spec)
sys.modules[name]=plugin_module
spec.loader.exec_module(plugin_module)

with tempfile.TemporaryDirectory() as directory:
    plugin=plugin_module.RssSelect()
    plugin.get_data_path=lambda: pathlib.Path(directory)
    plugin.get_data=lambda key: None
    plugin.init_plugin({})
    assert not plugin.get_state()
    assert plugin.get_service()==[]
    form,defaults=plugin.get_form()
    assert defaults['enabled'] is False
    assert 'RSS 地址' in str(form)
    assert '制作组' not in str(defaults)  # no candidate details hidden in saved defaults
    page=plugin.get_page()
    # Neo's dialog owns the plugin title; the page must not duplicate it.
    assert '最近提交' in str(page) and '暂无提交记录' in str(page)
    assert 'selection.sqlite3' not in str(page)
    plugin.stop_service()
    assert plugin.get_service()==[]
print('NEO_SMOKE_OK: import / disabled form / page / no schedule')

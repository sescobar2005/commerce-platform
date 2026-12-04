import os
import sys
import importlib.util
spec = importlib.util.spec_from_file_location("ec12d6a82ee3_add_review_response_report_appeal_tables", os.path.join(os.path.dirname(__file__), '..', 'alembic', 'versions', 'ec12d6a82ee3_add_review_response_report_appeal_tables.py'))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
print(f"Module loaded: {mod.__name__}")
print(f"Tables: {[name for name in dir(mod) if name.startswith('op')]}")
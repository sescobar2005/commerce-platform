import os
import sys
import sys
sys.path.insert(0, 'S:/Proyectos/Plataforma_Comercio/back/alembic/versions')
import sys
sys.path.insert(0, 'S:/Proyectos/Plataforma_Comercio/back/alembic/versions')
import importlib.util
spec = importlib.util.spec_from_file_location("ec12d6a82ee3_add_review_report_appeal_tables", "S:/Proyectos/Plataforma_Comercio/back/alembic/versions/ec12d6a82ee3_add_review_report_appeal_tables.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
print(f"Module loaded: {mod.__name__}")
print(f"Tables: {[name for name in dir(mod) if name.startswith('op')]}")
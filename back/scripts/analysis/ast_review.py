import ast, os

back = 'S:/Proyectos/Plataforma_Comercio/back'
fpath = os.path.join(back, 'src/core/reviews/services.py')
with open(fpath) as f:
    tree = ast.parse(f.read())

for node in ast.walk(tree):
    if isinstance(node, ast.ClassDef):
        methods = [n.name for n in node.body if isinstance(n, ast.FunctionDef)]
        print(f'CLASS: {node.name} at line {node.lineno}')
        for m in sorted(methods):
            print(f'  {m}')
    if isinstance(node, ast.FunctionDef):
        print(f'FUNCTION: {node.name} at line {node.lineno}')

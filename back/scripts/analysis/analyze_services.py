import os
path = 'S:/Proyectos/Plataforma_Comercio/back/src/core/reviews/services.py'
with open(path) as f:
    lines = f.readlines()
print(f'Total lines: {len(lines)}')
non_empty = sum(1 for l in lines if l.strip())
print(f'Non-empty lines: {non_empty}')
comment_only = sum(1 for l in lines if l.strip() and l.strip().startswith('#'))
print(f'Comment-only lines: {comment_only}')
code_lines = sum(1 for l in lines if l.strip() and not l.strip().startswith('#'))
print(f'Code lines: {code_lines}')

# Find all class definitions
print()
print('Class definitions:')
for i, line in enumerate(lines, 1):
    stripped = line.strip()
    if stripped.startswith('class '):
        print(f'  Line {i}: {stripped}')

# Find all method definitions
print()
print('Method definitions:')
for i, line in enumerate(lines, 1):
    stripped = line.strip()
    if stripped.startswith('    def '):
        print(f'  Line {i}: {stripped}')

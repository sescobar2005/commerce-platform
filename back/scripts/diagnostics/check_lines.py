import sys
path = 'S:/Proyectos/Plataforma_Comercio/back/src/core/reviews/services/store_review.py'
with open(path, 'r') as f:
    lines = f.readlines()
for i, line in enumerate(lines, 1):
    print(f'{i}: {line}', end='')
    if i > 25:
        break

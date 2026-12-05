import os, shutil
back = 'S:/Proyectos/Plataforma_Comercio/back'
for root, dirs, files in os.walk(back + '/src/core/reviews'):
    if '__pycache__' in dirs:
        shutil.rmtree(os.path.join(root, '__pycache__'))
        print(f'Removed: {os.path.join(root, "__pycache__")}')
print('Done clearing cache')

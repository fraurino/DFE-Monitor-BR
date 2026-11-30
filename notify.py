import json, subprocess
from pathlib import Path
for e in json.loads(Path('docs/data/historico.json').read_text()):
    title='[DFE '+e['id'][:16]+'] '+e['titulo'][:150]
    found=json.loads(subprocess.check_output(['gh','issue','list','--state','all','--search',e['id'][:16]+' in:title','--json','title'],text=True))
    if any(x['title']==title for x in found): continue
    subprocess.run(['gh','issue','create','--title',title,'--body',e['tipo']+' | '+e['categoria']+' | '+e['data']+'\n\n'+e['url']],check=True)

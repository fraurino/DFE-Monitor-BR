import json, os, re, hashlib, subprocess
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
BASE='https://www.nfe.fazenda.gov.br/portal/listaConteudo.aspx?tipoConteudo='
SOURCES={'Notas Técnicas':BASE+'04BIflQt1aY=','Manuais':BASE+'ndIjl+iEFdE=','Schemas XML':BASE+'BMPFMBoln3w=','Informes Técnicos':BASE+'hXzemuyNHW4=','Diversos':BASE+'/NJarYc9nus=','Avisos':'https://dfe-portal.svrs.rs.gov.br/CFF/Avisos'}
P=Path('docs/data'); P.mkdir(parents=True,exist_ok=True)
def load(name, default):
    p=P/name
    return json.loads(p.read_text(encoding='utf8')) if p.exists() else default
def save(name,obj):
    (P/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
def collect(cat,url):
    response=requests.get(url,timeout=40,headers={'User-Agent':'DFE-Monitor-BR/1.0'})
    response.raise_for_status()
    soup=BeautifulSoup(response.content,'html.parser')
    rows={}
    for a in soup.select('a[href]'):
        href=a['href']; title=' '.join(a.stripped_strings)
        if not title or not re.search(r'exibirArquivo|\\.pdf|\\.zip|/Avisos/|/Aviso/',href,re.I): continue
        link=urljoin(response.url,href)
        if not link.startswith('https://'): continue
        key=hashlib.sha256(link.encode()).hexdigest()
        rows[key]={'titulo':title,'url':link,'categoria':cat}
    if not rows: raise ValueError('Nenhum documento reconhecido; revisar coletor')
    return rows
def main():
    old=load('documentos.json',{}); history=load('historico.json',[]); status=load('status.json',{})
    now=datetime.now(timezone.utc).isoformat()
    for cat,url in SOURCES.items():
        try:
            current=collect(cat,url)
            previous=old.get(cat)
            if previous is not None:
                for key,item in current.items():
                    if previous.get(key)!=item:
                        event={'data':now,'tipo':'novo' if key not in previous else 'alterado',**item}
                        event['id']=hashlib.sha256(json.dumps(event,sort_keys=True).encode()).hexdigest()
                        history.append(event)
                # preserve previously observed documents in history; no automatic deletion alert
            old[cat]=current
            status[cat]={'ok':True,'consulta':now,'total':len(current)}
        except Exception as exc:
            status[cat]={'ok':False,'consulta':now,'erro':str(exc),'ultima_consulta_valida':status.get(cat,{}).get('consulta') if status.get(cat,{}).get('ok') else status.get(cat,{}).get('ultima_consulta_valida')}
    save('documentos.json',old); save('historico.json',history); save('status.json',status)
    if not any(x['ok'] for x in status.values()): print('Todas as fontes falharam')
if __name__=='__main__': main()

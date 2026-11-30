import json, os, re, hashlib, subprocess
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor
import providers_expanded as expanded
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
def parse_svrs(soup,url):
    rows={}
    for article in soup.select('#pagedlistItens article.conteudo-lista__item'):
        title=article.select_one('.conteudo-lista__item__titulo a[id]')
        date=article.select_one('time[datetime]')
        org=article.select_one('.lista-categoria a')
        if not title or not date or not org:
            raise ValueError('Estrutura de aviso incompleta')
        source_id=title['id'].lstrip('#')
        if not source_id.isdigit():
            raise ValueError('ID de aviso inválido')
        key='SVRS-CFF-'+source_id
        if key in rows:
            raise ValueError('ID de aviso duplicado')
        item={'id_origem':source_id,'categoria':'Avisos','tipo_documento':'HTML',
              'fonte':'SVRS - Conformidade Fácil','orgao':org.get_text(' ',strip=True),
              'titulo':title.get_text(' ',strip=True),
              'data_publicacao':datetime.strptime(date['datetime'],'%d/%m/%Y').date().isoformat(),
              'url':url}
        article.select_one('header').decompose()
        for tag in article.select('script,style'):
            tag.decompose()
        item['descricao']=' '.join(article.get_text(' ',strip=True).split())
        if not item['descricao']:
            raise ValueError('Aviso sem conteúdo')
        item['hash_conteudo']=hashlib.sha256(json.dumps(item,sort_keys=True,ensure_ascii=False).encode('utf8')).hexdigest()
        rows[key]=item
    if not rows:
        raise ValueError('Nenhum aviso SVRS reconhecido')
    return rows

def collect(cat,url):
    response=requests.get(url,timeout=40,headers={'User-Agent':'DFE-Monitor-BR/1.0'})
    response.raise_for_status()
    soup=BeautifulSoup(response.content,'html.parser')
    if cat=='Avisos':
        return parse_svrs(BeautifulSoup(response.content,'html.parser',from_encoding='utf-8'),url)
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
    registry={**{k:(v,'legacy',5) for k,v in SOURCES.items()},**expanded.SOURCES}
    def run(entry):
        cat,(url,kind,minutes)=entry
        last=status.get(cat,{}).get('consulta')
        if last and (datetime.fromisoformat(now)-datetime.fromisoformat(last)).total_seconds()<minutes*60-30:
            return cat,url,None,None
        try:
            return cat,url,collect(cat,url) if kind=='legacy' else expanded.collect(cat,url,kind),None
        except Exception as exc:
            return cat,url,None,exc
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(run,registry.items()))
    seen_notices={v.get('id_origem') for k,items in old.items() if k=='Avisos' or k.endswith('— Avisos') for v in items.values()}
    for cat,url,current,error in results:
        if current is None and error is None: continue
        try:
            if error: raise error
            previous=old.get(cat)
            if previous is not None:
                for key,item in current.items():
                    if previous.get(key)!=item:
                        if (cat=='Avisos' or cat.endswith('— Avisos')) and key not in previous and item.get('id_origem') in seen_notices: continue
                        if cat=='Avisos' or cat.endswith('— Avisos'): seen_notices.add(item.get('id_origem'))
                        event={'data':now,'tipo':'novo' if key not in previous else 'alterado',**item}
                        event['id']=hashlib.sha256(json.dumps(event,sort_keys=True).encode()).hexdigest()
                        history.append(event)
                # preserve previously observed documents in history; no automatic deletion alert
            old[cat]={**(previous or {}),**current} if cat=='Avisos' or cat in expanded.SOURCES else current
            status[cat]={'ok':True,'consulta':now,'total':len(old[cat]),'url':url,'total_pagina':len(current)}
        except Exception as exc:
            status[cat]={'ok':False,'url':url,'consulta':now,'erro':str(exc),'ultima_consulta_valida':status.get(cat,{}).get('consulta') if status.get(cat,{}).get('ok') else status.get(cat,{}).get('ultima_consulta_valida')}
    save('documentos.json',old); save('historico.json',history); save('status.json',status)
    if not any(x['ok'] for x in status.values()): print('Todas as fontes falharam')
if __name__=='__main__': main()

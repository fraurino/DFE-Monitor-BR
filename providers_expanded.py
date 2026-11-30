import re, json, hashlib
from urllib.parse import urljoin, urlsplit, urldefrag
import requests
from bs4 import BeautifulSoup

SV='https://dfe-portal.svrs.rs.gov.br/'
RF='https://www.gov.br/receitafederal/pt-br/'
NF='https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/'
SOURCES={}
def add(name,url,kind,minutes):
    SOURCES[name]=(url,kind,minutes)
for model in ('Nfe','Nfce','Cte','Mdfe','Bpe','Nf3e','NFCom','NFAg','NFGas','DCE','Nfabi'):
    add('SVRS '+model+' — Documentos',SV+model+'/Documentos','links',5)
    add('SVRS '+model+' — Avisos',SV+model+'/Avisos','notices',5)
for name,path in [('RTC','rtc'),('Produção','documentacao-atual'),('Homologação','producao-restrita/documentacao-tecnica-rtc-producao-restrita')]:
    add('NFS-e — '+name,NF+path,'links',5)
for label,path in [('Classificação tributária','ClassificacaoTributaria'),('Crédito presumido','TabelaCreditoPresumido'),('Serviços','Servicos')]:
    add('CFF — '+label,SV+'CFF/'+path,'snapshot',15)
for table in ('indOper','anexos'):
    add('API CFF — '+table,'https://cff.svrs.rs.gov.br/api/v1/consultas/'+table,'json',15)
add('Receita Federal — RTC',RF+'acesso-a-informacao/acoes-e-programas/reforma-tributaria-do-consumo','links',60)
add('Receita Federal — Manuais RTC',RF+'centrais-de-conteudo/publicacoes/manuais/reforma-tributaria-do-consumo','links',60)
add('Calendário fiscal — RTC',RF+'acesso-a-informacao/acoes-e-programas/reforma-tributaria-do-consumo/orientacoes-da-reforma-tributaria/cronograma','snapshot',15)
for repo in ('calculadora-rtc-regime-regular','calculadora-rtc-simples-nacional','calculadora-rtc-gerador-danfse'):
    add('GitHub — '+repo,'https://api.github.com/repos/ReceitaFederal/'+repo+'/commits?per_page=20','github',15)
add('CGIBS — Notícias','https://www.cgibs.gov.br/noticias','links',60)
add('CONFAZ — Legislação','https://www.confaz.fazenda.gov.br/legislacao','links',30)
add('DOU — Pesquisa fiscal','https://www.in.gov.br/consulta/-/buscar/dou?q=%22IBS%22%20%22CBS%22','links',30)
add('SEFAZ MA — Publicações','https://www.sefaz.ma.gov.br/','links',60)
def digest(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()
def collect(name,url,kind):
    r=requests.get(url,timeout=(5,12),headers={'User-Agent':'DFE-Monitor-BR/2.0','Accept':'application/json' if kind in ('json','github') else 'text/html'})
    r.raise_for_status()
    rows={}
    def item(key,title,link,**fields):
        rows[key]={'titulo':title,'url':link,'categoria':name,**fields}
    if kind=='github':
        for c in r.json():
            item(c['sha'],c['commit']['message'].splitlines()[0],c['html_url'],data_publicacao=c['commit']['committer']['date'][:10],id_origem=c['sha'])
    elif kind=='json':
        obj=r.json()
        if not isinstance(obj,(dict,list)) or not obj: raise ValueError('Resposta JSON vazia ou incompatível')
        canonical=json.dumps(obj,sort_keys=True,ensure_ascii=False)
        item('snapshot',name,url,hash_conteudo=digest(canonical),descricao=canonical)
    else:
        soup=BeautifulSoup(r.content,'html.parser',from_encoding='utf-8')
        if kind=='notices':
            for a in soup.select('article.conteudo-lista__item'):
                t=a.select_one('.conteudo-lista__item__titulo a[id]')
                dt=a.select_one('time')
                if not t or not dt: continue
                ident=t['id'].lstrip('#')
                org=a.select_one('.lista-categoria')
                author=org.get_text(' ',strip=True) if org else ''
                date=dt.get_text(' ',strip=True)
                m=re.search(r'(\d{2})/(\d{2})/(\d{4})',date)
                h=a.select_one('header')
                title=t.get_text(' ',strip=True)
                if h: h.decompose()
                body=' '.join(a.stripped_strings)
                item('SVRS-'+ident,title,url,id_origem=ident,orgao=author,descricao=body,data_publicacao='-'.join(reversed(m.groups())) if m else '',hash_conteudo=digest(body))
        else:
            main=soup.select_one('#content-core, main, #content, .conteudo-lista__body')
            if not main: raise ValueError('Área principal não reconhecida')
            for x in main.select('script,style,nav,footer,header'): x.decompose()
            if kind=='snapshot':
                body=' '.join(main.stripped_strings)
                if len(body)<100: raise ValueError('Conteúdo insuficiente')
                item('snapshot',name,url,hash_conteudo=digest(body),descricao=body)
            else:
                for a in main.select('a[href]'):
                    title=' '.join(a.stripped_strings)
                    link=urldefrag(urljoin(r.url,a['href']))[0]
                    if len(title)<8 or not link.startswith('https://') or link==r.url: continue
                    if not re.search(r'\.pdf|\.zip|\.xlsx?|\.xsd|@@download|exibirArquivo|nota.t.cnica|schema|leiaute|manual|informe|ajuste.sinief|conv.nio|cotepe|reforma.tribut|\bIBS\b|\bCBS\b|not.cia|cronograma|portaria|resolu',title+' '+link,re.I): continue
                    item(digest(link),title,link)
    if not rows: raise ValueError('Nenhum registro reconhecido; validar seletor ou acesso')
    return rows

# RPA Contas a Pagar - ContaFacil BPO

Solucao para processar lotes, operar ERP desktop e portal, raspar catalogo,
extrair PDFs, lançar faturas e enviar o resumo por e-mail.

## Arquitetura

```text
main.py
  -> config
  -> modules/lote
  -> modules/catalogo
  -> modules/faturas
  -> modules/erp
  -> modules/portal
  -> modules/desktop
  -> modules/email
  -> saida/ e estado/
```

`main.py` apenas interpreta comandos e orquestra os modulos. Regras puras ficam
nos modulos para serem testadas sem rede.

## Instalacao

```powershell
cd robo
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
```

Inicie os sistemas em outro terminal:

```powershell
py sistema\servidor.py --reset
py sistema\erp_desktop.py
```

## Configuracao

Copie `.env.example` para `.env` e ajuste os valores. Nunca versione o `.env`.
O `.env` aceita nomes da configuracao exigida pela prova. Senhas e tokens sao
mascarados pelo comando `config`.

## Execucao

Executar a partir da pasta `robo`:

```powershell
py main.py
py main.py config
py main.py lote
py main.py desktop
py main.py catalogo
py main.py faturas
py main.py erp
py main.py portal
py main.py email
py main.py tudo
py main.py tudo --limpar-estado
```

Codigos de saida: `0` sucesso, `130` interrupcao pelo usuario e outro valor
diferente de zero em falha.

## Testes

```powershell
py -m pytest tests
```

## Decisoes e limitacoes

1. Usei `pandas/openpyxl` para o Excel em vez de gravar arquivos XLSX manualmente;
   descartamos XML manual porque a biblioteca garante abas, tipos e ordenacao.
2. Usei filas `queue.Queue` com dois workers no ERP; descartamos lancamento serial
   porque a fila separa producao, consumo e retry sem duplicar a logica.
3. Usei Selenium para o portal; descartamos chamadas HTTP diretas pois a interface
   exige login, JavaScript, iframe, confirm e nova aba.
4. Usei estado JSON por item; descartei banco local por ser mais complexo para o
   volume da prova e manter retomada simples.
5. Usei backoff proprio em vez de adicionar Tenacity; assim todos os retries ficam
   visiveis e dependem apenas de biblioteca ja instalada.

Limitacoes conhecidas:

- A deteccao de layouts de PDF usa regex para exemplos fornecidos. Layouts novos
  podem exigir tabelas de padroes ou OCR.
- O desktop depende da posicao e titulo da janela do ERP. Em mais monitores ou
  alta DPI, seria necessario resolver a escala e validar o status apos cada tecla.

# PDD - Processo de Contas a Pagar

## Matriz de viabilidade

| Etapa | Regras claras | Dados estruturados | Volume/repeticao | Estabilidade | Decisao |
|---|---|---|---|---|---|
| Normalizacao dos lotes | Sim | CSV com separador ponto e virgula | Alto | Alta | Automatizar |
| Lancamento ERP desktop | Sim | Resultado CSV | Medio | Sistema local legado | Automatizar |
| Portal de faturas | Sim | Paginas e API interna | Medio | Simulada, acesso controlado | Automatizar |
| Catalogo | Sim | HTML estavel | Baixo/medio | Alta | Automatizar |
| Extracao de PDFs | Regex por layout | PDFs com layouts conhecidos | Medio | Layout pode variar | Automatizar com pendencias |
| Lancamento ERP API | Sim | XLSX e JSON | Medio | Instabilidade controlada com retry | Automatizar |
| Email | Sim | Arquivos de saida | Baixo | SMTP local | Automatizar |

## AS-IS

O operador recebe os lotes, corrige formatos manualmente, verifica CNPJ e alçada,
consulta o cadastro de fornecedores, digita pagamentos no ERP legado, abre o portal,
aprova faturas elegiveis e envia um resumo ao gestor.

## TO-BE

O robô normaliza os lotes, aplica cadastro e alçada, gera evidencias no ERP,
raspa o catalogo, extrai PDFs e cotacoes, lança faturas pela API com fila e retry,
aprova no portal dentro dos limites, persiste o estado e envia o Excel por e-mail.

## Regras e excecoes

Erros de valor interrompem o lote atual. CNPJ invalido vira rejeicao; alçada,
cadastro e limite de Marketing podem mandar para auditoria. Faturas ilegiveis,
sem campos ou fornecedores desconhecidos ficam em pendencias. Faturas acima da
alçada do portal aguardam humano.

## Sistemas, entradas e saidas

- Dados: lotes CSV, fornecedores XLSX e PDFs em `dados/`.
- ERP desktop: pagamentos aprovados por PyAutoGUI e evidencia em `saida/evidencias/`.
- Portal: credenciais em ambiente; pendencias e aprovacoes em CSV.
- ERP API: token Bearer e faturas da aba `faturas`.
- E-mail: SMTP configuravel e anexo `relatorio_faturas.xlsx`.

## Controles e riscos

A alçada e os limites sao definidos pela configuracao da empresa e nao podem ser
hard-coded. O robô deve ter segregacao entre aprovador e lancador: aprovacoes
devem ser revisadas por outro papel humano antes de pagamentos sensiveis.
Execucoes repetidas podem ser idempotentes por estado e pelo sistema.

Se o estado diz lancado mas o ERP nao tem o registro, o robô deve consultar o
ERP por numero antes de aceitar o estado. Neste projeto a API nao oferece consulta,
entao o estado e uma aceleracao local; em divergencia o item deve ser marcado
para conciliacao humana e nunca forçar um novo lancamento automaticamente.

Se o processo cair no meio, o estado grava a cada item concluido. ERP ja lancado
usa `JA_LANCADO` sem POST; portal aprovado reutiliza protocolo e centro de custo.

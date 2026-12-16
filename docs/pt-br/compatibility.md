# Compatibilidade

A aplicação utiliza uma única linha de código para Frappe 15 e 16. O Frappe é instalado pelo Bench e não como dependência pip desta aplicação.

## Baselines da CI

| Tag do Frappe | Python | Node | MariaDB |
| ------------- | ------ | ---- | ------- |
| `v15.130.1`   | 3.11   | 22   | 10.6    |
| `v16.65.0`    | 3.14   | 24   | 11.8    |

Esses são os patches mínimos verificados de cada major. A instalação limpa, a suíte completa de servidor e os comandos plan/apply passam nas duas baselines em ambientes descartáveis.

Os metadados limitam as majors a `>=15.130.1,<17`; não expressam a baseline específica do v16. Patches anteriores dentro dessas majors não são verificados pela matriz. O código Python utiliza 3.11 ou superior; cada versão do Frappe mantém seus próprios requisitos de execução.

## Execução e testes

As importações de execução são limitadas ao Frappe e à biblioteca padrão. Ferramentas de documentação e build são requisitos de desenvolvimento separados.

A mesma matriz v15/v16 valida instalação incorporada somente pelo wheel e app instalado. Ambos usam os mesmos handlers nativos. Testes da API com handlers em memória dispensam instalação do Frappe.

## Verificações de automação

A suíte do app e o consumidor instalado por wheel cobrem exportação nativa, apply sob lock, relatórios versionados e convergência no Frappe v15/v16. Processos independentes verificam contenção, espera, liberação após falha/encerramento da conexão e manutenção durante DDL real. A validação estrutural dos schemas roda no job de pacote com validador exclusivo de desenvolvimento. Consulte os [comandos de teste](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/blob/main/CONTRIBUTING.md#tests).

## Verificações de ownership persistente

A integração com app verifica permissões do estado, isolamento do contexto do consumidor, reconciliação após commit/rollback, adoção explícita e os quatro tipos nativos durante alterações reais de schema. Fixtures somente wheel repetem o fluxo com backend SQLite externo durável de testes, sem registrar o app Provisioning. Execute apenas em sites descartáveis.

## Verificações de histórico durável

Fixtures do app e do wheel verificam transações independentes de histórico após rollback dos recursos, erros nativos sanitizados, falhas anteriores ao plano, paginação e encerramento de processo. O consumidor do wheel fornece backend externo com histórico sem registrar o app. DDL real falho preserva diagnóstico dos lotes concluídos e alerta conservador de schema; histórico nunca significa rollback completo.

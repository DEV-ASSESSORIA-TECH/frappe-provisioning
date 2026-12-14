# Compatibilidade

A aplicação utiliza uma única linha de código para Frappe 15 e 16. O Frappe é instalado pelo Bench e não como dependência pip desta aplicação.

## Baselines da CI

| Tag do Frappe | Python | Node | MariaDB |
| ------------- | ------ | ---- | ------- |
| `v15.130.1`   | 3.11   | 22   | 10.6    |
| `v16.65.0`    | 3.14   | 24   | 11.8    |

Esses são os patches mínimos verificados de cada major. A instalação limpa, a suíte completa de servidor e os comandos plan/apply passam nas duas baselines em ambientes descartáveis. Execução remota e publicação têm estados separados; consultar o [roadmap](roadmap.md#compatibilidade-e-infraestrutura).

Os metadados limitam as majors a `>=15.130.1,<17`; não expressam a baseline específica do v16. Patches anteriores dentro dessas majors não são verificados pela matriz. O código Python utiliza 3.11 ou superior; cada versão do Frappe mantém seus próprios requisitos de execução.

A CI semanal acompanha `version-15` e `version-16`, apresentando os commits utilizados. Ela não altera as baselines fixadas.

## Execução e testes

As importações de execução são limitadas ao Frappe e à biblioteca padrão. Ferramentas de documentação e build são requisitos de desenvolvimento separados.

Testes puros utilizam `unittest.TestCase`. Testes de integração utilizam a classe base do Frappe selecionada pelo utilitário compartilhado conforme a major instalada.

A mesma matriz v15/v16 valida instalação incorporada somente pelo wheel e app instalado. Ambos usam os mesmos handlers nativos. Testes da API com handlers em memória dispensam instalação do Frappe.

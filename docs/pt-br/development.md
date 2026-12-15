# Desenvolvimento

Esta página apresenta a tradução manual das convenções. O [guia em inglês](https://dev-assessoria-tech.github.io/frappe-provisioning/development/) é a fonte principal.

## Ambiente de desenvolvimento

```bash
bench get-app https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
cd apps/frappe_provisioning
pre-commit install
```

## Escopo

- A aplicação depende somente do Frappe. Não importa, referencia nem pressupõe outra aplicação.
- Código, testes, documentação e exemplos não contêm regras específicas de domínio de negócio, produto ou país.
- Os exemplos e testes utilizam DocTypes do núcleo do Frappe, como `ToDo`, `Note` e `User`.
- Particularidades de aplicações consumidoras permanecem nessas aplicações, registradas por hooks ou entradas explícitas da API.

## Idioma

Código, comentários, docstrings, documentação principal, commits, nomes de arquivos e diretórios são escritos em inglês. Textos de interface são escritos em inglês dentro de `_()`.

`docs/pt-br/` contém a tradução manual para português do Brasil. Traduzir os textos e a navegação; preservar identificadores, comandos e exemplos de código.

## Nomenclatura

Seguir as convenções do Frappe:

- DocTypes: Title Case e singular, como `Provisioning Run`.
- Campos, módulos Python, funções e variáveis: `snake_case`.
- Classes: `PascalCase`.
- Documentação: nomes em minúsculas com hífens, como `manifest-format.md`, exceto arquivos padrão da raiz, como `README.md` e `CONTRIBUTING.md`.

Utilizar os termos de [conceitos](concepts.md). Adicionar um termo à fonte em inglês antes de utilizá-lo no código.

## Estilo de código

Verificado pelo pre-commit:

- Python: Ruff e ruff-format, indentação com tabulação e limite de 110 caracteres por linha.
- JSON de schemas de DocType: indentação de um espaço, conforme escrita pelo Frappe.

## Testes

- Testes puros herdam de `unittest.TestCase`; testes de integração importam a classe base compartilhada de `frappe_provisioning.tests.integration`.
- Toda mudança de comportamento Python acompanha um teste.
- Executar com:

```bash
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --app frappe_provisioning --test-category all
```

No Frappe v16, `--test-category all` seleciona explicitamente todas as categorias. Omitir essa opção no v15.

## Git

- Commits são feitos diretamente em `main`.
- Contribuições externas chegam como pull requests para `main`.
- Mensagens seguem [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): description`.
  - Tipos: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`.
  - Escopo opcional: área alterada, como `engine`, `handlers` ou `docs`.

## Documentação

A documentação descreve o estado atual do projeto.

- Utilizar o presente, sem datas, histórico ou planos: evitar “hoje”, “adicionado”, “novo”, “agora”, “anteriormente” e “será”.
- O histórico pertence ao `git log`.
- Funcionalidades ausentes aparecem somente no [roadmap](roadmap.md). Seu estado é atualizado no mesmo commit da implementação ou alteração. Somente o mantenedor confirma o estado Concluído.
- Documentar o comportamento no mesmo commit; remover descrições que deixam de ser verdadeiras.
- Cada fato tem uma fonte principal; os demais locais apontam para ela.
- Preferir listas, tabelas e exemplos a parágrafos extensos.
- Manter o inglês em `docs/` e as páginas equivalentes em `docs/pt-br/`, com os mesmos caminhos relativos.
- Atualizações da fonte em inglês acompanham a tradução no mesmo commit. A CI verifica cobertura de páginas e links nos dois idiomas.

## Verificações independentes

```bash
python -m unittest discover -s tests
python -m unittest frappe_provisioning.tests.test_engine frappe_provisioning.tests.test_dependencies frappe_provisioning.tests.test_comparison frappe_provisioning.tests.test_child_tables
python -m pip install -r requirements/ci.txt
pre-commit run --all-files
python -m build
python -m twine check dist/*
python scripts/check_package.py
```

Testes de integração exigem um site descartável. Criam registros e schema e podem confirmar transações durante a limpeza. Não executar em um site operacional.

Consultar [compatibilidade](compatibility.md) e [automação](automation.md) para CI, documentação e releases.

O CI de servidor instala primeiro o wheel e uma fixture consumidora em um site novo, sem registrar o app Provisioning no Bench ou site. Verifica seleção por hooks, documentos, Singles, estratégias de child tables, permissões e idempotência. A suíte do app instalado e os comandos executam depois em outro site descartável. Nunca execute `scripts/check_embedded.py` em site operacional.

A suíte de schema cobre projeção de metadados sem escrita, dependências explícitas e transitivas, campos escalares e de tabela, Singles, preservação de políticas, níveis de permissão e valores padrão do DDL. O fixture consumidor instalado pelo wheel também provisiona um Custom Field antes de cada pai ou Single dependente. A limpeza dos testes remove colunas órfãs pela API nativa `delete_fields`, restrita aos DocTypes descartáveis dos fixtures.

Testes de segurança provocam uma falha real de conversão MariaDB usando uma coluna Data órfã com dados não numéricos e tentam criar um Custom Field Int após escrever um documento. Verificam metadados/dados persistidos após rollback do CLI, a coluna física inalterada, o estado retido e diagnósticos corretos. Efeitos de saves nativos também verificam rollback de validate final e commit de instabilidade managed. A validação pelo wheel repete o cenário de DDL com falha pela API incorporada sem registrar o app Provisioning. Estes testes exigem sites descartáveis.

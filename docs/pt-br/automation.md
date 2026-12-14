# Automação

## CI

`CI` executa em pull requests, pushes para `main`, acionamento manual e verificações semanais de compatibilidade.

- Linters: pre-commit e Ruff.
- Unit: testes independentes do motor em Python 3.11 e 3.14.
- Server: todas as categorias e relatórios JUnit em Bench e site descartáveis nas duas [baselines](compatibility.md#baselines-da-ci).
- Package: build de wheel e sdist, validação com Twine e verificação de conteúdo e versão.
- Documentation: cobertura das traduções manuais e builds estritos do Zensical, incluindo links internos e âncoras nos dois idiomas.
- Required checks: falha quando qualquer verificação anterior falha, é cancelada ou ignorada.

Os bancos da CI utilizam containers em uma rede isolada de teste sem TLS; o cliente MariaDB do runner é configurado para esses bancos descartáveis. Relatórios JUnit utilizam caminhos absolutos no diretório de logs do Bench, pois o Frappe altera o diretório de trabalho. Logs de falhas são preservados por sete dias. Execuções semanais acompanham as branches do Frappe; as demais utilizam tags fixadas. Actions são fixadas por SHA de commit.

O Dependabot abre PRs semanais para dependências Python e Actions. Atualizações patch/minor são agrupadas; majors permanecem separadas. Ele não atualiza as tags do Frappe instaladas pelo Bench.

## Documentação

A navegação agrupa páginas em Guia de uso e Desenvolvimento sem alterar as URLs. O cabeçalho oferece os temas do sistema, claro e escuro. As duas configurações utilizam recursos nativos do Zensical para navegação, paleta e SVG por Mermaid.

`docs/` contém a fonte principal em inglês. `docs/pt-br/` contém a tradução manual. O seletor no cabeçalho aponta para o inglês na URL principal e para o português em `/pt-br/`. Dependências de documentação ficam em `requirements/docs.txt`.

```bash
python -m pip install -r requirements/docs.txt
zensical serve
zensical build --clean --strict
zensical build --config-file zensical.pt-br.toml --clean --strict
```

A configuração em inglês exclui `docs/pt-br/`. A configuração em português utiliza esse diretório como fonte e grava em `site/pt-br/`. Executar o build em inglês antes do português para produzir o artefato completo em `site/`. Para visualizar somente o português, utilizar `zensical serve --config-file zensical.pt-br.toml`.

O workflow do Pages baixa o artefato produzido pela CI bem-sucedida do commit exato de `main`. Publica no [GitHub Pages](https://dev-assessoria-tech.github.io/frappe-provisioning/) e verifica por HTTP o HTML, as páginas vinculadas, os estilos, os scripts e os demais assets da mesma origem.

Preparação do artefato e publicação executam em jobs separados; somente a publicação tem permissões de escrita no Pages e OIDC. Esse fluxo segue o padrão de múltiplos jobs e evita a consulta imediata afetada pela [issue 451 do deploy-pages](https://github.com/actions/deploy-pages/issues/451).

O acionamento manual exige uma execução bem-sucedida da CI para `main` cujo artefato ainda esteja disponível. Um artefato expirado exige uma nova execução da CI.

## Releases

O release-please mantém um PR de release utilizando Conventional Commits, o manifest de releases e a versão do pacote Python. O mantenedor faz o merge manual após os checks. Release-please gerencia somente o PR; um publicador separado verifica o commit de merge contra a CI bem-sucedida de main e cria a tag e a GitHub Release naquele SHA exato. Avançar main não altera o commit publicado. Tags existentes precisam corresponder ao SHA e nunca são movidas.

O manifest começa em `0.0.1`. Antes de 1.0, funcionalidades incrementam a versão minor, incluindo a primeira release de funcionalidades `0.1.0`. O release-please atualiza `frappe_provisioning/__init__.py` e o changelog; o Flit lê a versão dinamicamente.

Uma release publicada aciona o build a partir da tag. A publicação exige CI bem-sucedida para o commit exato de `main`, correspondência entre tag e versão e validação do conteúdo de wheel e sdist. Reexecuções substituem os assets de mesmo nome sem criar outra release.

Utilizar o parâmetro manual `tag` do workflow Release para reconstruir assets de uma release existente. Deixar vazio para atualizar o PR de release. O fluxo não publica no PyPI.

## Configuração do repositório

A ativação exige:

1. Fonte do Pages: **GitHub Actions**.
1. GitHub App restrito a este repositório, com **Contents: read/write** e **Pull requests: read/write**. Não exige escrita em Actions.
1. Variável `RELEASE_APP_ID` e secret `RELEASE_APP_PRIVATE_KEY`.
1. Regra em `main` exigindo **Required checks** e validação atualizada. Administradores mantêm bypass para o fluxo de commits diretos do mantenedor; PRs de release têm merge manual.
1. Actions habilitadas, incluindo as referenciadas pelos workflows.

O App permite que eventos de seus PRs e releases acionem workflows. Configuração ausente causa uma falha explícita. A CI não recebe as credenciais do App.

Os estados de publicação e ativação ficam no [roadmap](roadmap.md#compatibilidade-e-infraestrutura). Segredos não pertencem a manifests, logs ou ao controle de versão.

A classificação de conteúdo seleciona jobs de código e documentação separadamente. O check obrigatório verifica todos os jobs selecionados. Execuções agendadas e `force_full` manual executam todos os grupos. Formatação Markdown, cobertura de traduções e builds estritos validam a documentação.

Evidências ficam em artefatos do Actions. A reutilização verifica conteúdo Git imutável, workflow, tentativa original e jobs aprovados pela API do GitHub. Resultados expiram sete dias após o job original; reutilização não renova o prazo. Evidência ausente ou não verificável exige novas verificações. Execuções agendadas ignoram a reutilização e não comprovam as versões fixadas.

Pages exige jobs de documentação verificados para o commit exato da main, mesmo quando outros grupos falham. O deployment compara o fingerprint com a última publicação aprovada e rejeita documentação superada na main. Apenas artefatos construídos na main são reutilizados; validação somente de PR exige build na main sem repetir lint. Releases preservam aprovação de CI no commit exato da main e reconstroem pacotes no tag.

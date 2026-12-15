# Automação

## CI

`CI` atende PRs, pushes na main, acionamentos manuais e verificações semanais do upstream. Um planejador leve e o agregador estável `Required checks` executam em cada evento; jobs caros são condicionais.

| Grupo         | Verificações                                                                                                           |
| ------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Linters       | Pre-commit e Ruff                                                                                                      |
| Unit          | Motor puro em Python 3.11 e 3.14                                                                                       |
| Server        | Consumidor incorporado pelo wheel, suíte do app instalado e CLI nos dois [baselines](compatibility.md#baselines-da-ci) |
| Automation    | Testes independentes de scripts e da API pública                                                                       |
| Package       | Build wheel/sdist, metadados, conteúdo e versões                                                                       |
| Documentation | Formatação Markdown, cobertura de traduções e builds estritos inglês/pt-BR com links e âncoras                         |

### Seleção e identidade

O planejador registra a tree Git realmente obtida e fingerprints dos caminhos, modos e blobs de cada grupo, incluindo ferramentas e configuração compartilhada dos workflows. PRs usam o diff completo contra o merge-base; pushes usam o intervalo anterior/atual. A validação considera o resultado do merge de teste, sem presumir que o head da PR equivale ao merge final.

Alterações somente de documentação reutilizam checks equivalentes de código. Alterações somente de código reutilizam checks equivalentes de documentação e não publicam site inalterado. Caminhos desconhecidos e políticas compartilhadas de CI invalidam todos os grupos. Mudanças de versão invalidam grupos de código/pacote; README pertence à documentação na validação normal. Pacotes de release sempre reconstroem com o README atual.

Bases de diff indisponíveis forçam validação nova de todos os grupos, sem interromper o planejamento. Arquivos Python da documentação e seus testes invalidam lint Python e checks de documentação; alterações apenas de texto não invalidam testes de servidor.

### Reutilização verificada

Artefatos do Actions guardam plano e evidências: repositório, commit/tree testados, fingerprints, tentativas originais e jobs de origem. A API do GitHub verifica entradas Git imutáveis, identidade do workflow e todos os jobs aprovados das matrizes. A reutilização funciona entre commits, PRs, merges squash/rebase e forks quando as entradas correspondem.

Resultados expiram sete dias após o job original. Reutilização não renova prazos nem considera jobs ignorados como executados. Evidência ausente, expirada ou não verificável exige checks novos; a primeira execução estabelece a base. Jobs falhos não autorizam reutilização. Um job aprovado de documentação permanece utilizável quando outro grupo falha.

`Required checks` aceita execuções aprovadas ou origens verificadas e rejeita skips sem comprovação. O resumo explica decisões e fornece links de origem. Uma execução pequena de planejamento/aprovação permanece necessária mesmo sem repetir testes.

Execuções semanais seguem branches upstream, ignoram reutilização e não comprovam os baselines fixados. `force_full` manual executa todos os grupos sem reutilização. Dependabot acompanha dependências declaradas de Actions e Python; não altera baselines fixados do Frappe.

A reutilização autentica o checkout pelo log pequeno de um job dedicado que não executa código do repositório. Um artefato que declara outro SHA de merge ou tree é rejeitado mesmo quando o pai corresponde ao head da PR.

Redirecionamentos de artefatos e logs removem credenciais ao mudar de origem. Downloads HTTPS não podem mudar para HTTP.

Evidências registram o ID e a tentativa executada de cada job da matriz. Reexecuções parciais preservam jobs aprovados de tentativas anteriores sem renovar seus prazos; execuções novas com falha substituem sucessos antigos.

A busca usa nomes de artefatos com o fingerprint do grupo e no máximo três candidatos por grupo. O limite é 30 segundos e 40 requisições; evidência indisponível exige checks novos e informa o motivo do fallback.

Testes de contrato exercitam busca por fingerprint, tentativas por job, rejeição de falhas novas e publicação antecipada pelo parser real de evidências, com transporte REST simulado e entradas Git imutáveis.

Um job com estado `in_progress` desatualizado só é aceito quando o GitHub informa sucesso, horários de início e término ordenados, todas as etapas concluídas e a etapa `Complete job` bem-sucedida. Jobs em execução ou sem sucesso continuam inválidos.

## Documentação

Páginas em inglês ficam em `docs/`; traduções manuais espelham a estrutura em `docs/pt-br/`. As duas navegações preservam URLs existentes. O build inglês precede o português para montar `site/` e `site/pt-br/`.

```bash
python -m pip install -r requirements/docs.txt
python -m scripts.check_docs
zensical build --clean --strict
zensical build --config-file zensical.pt-br.toml --clean --strict
```

Pages é acionado apenas na main após a aprovação da documentação, sem aguardar jobs de servidor ou o workflow CI completo. Exige checks verificados para o commit de origem aprovado da main. Compara o fingerprint do site com a última publicação aprovada e publica apenas mudanças. Artefatos construídos na main podem ser reutilizados; validação somente de PR exige build confiável na main sem repetir lint. Artefatos expirados também exigem reconstrução.

Preparação e deployment usam jobs separados; apenas deployment recebe escrita Pages e OIDC. Uma verificação final rejeita documentação superada na main. A publicação verifica HTML, páginas vinculadas, estilos, scripts e assets da mesma origem por HTTP.

O `CHANGELOG.md` gerado é verificado por links locais e conflitos, mas excluído da formatação Markdown porque release-please controla seu formato. Links de Markdown na raiz e cobertura de traduções são verificados junto com as páginas.

Apenas o estado mais recente do deployment comprova sucesso; falhas e deployments inativos exigem publicação nova mesmo quando o histórico contém sucesso. A preparação solicita leitura de Deployments, inclusive em repositórios privados.

Avanços da main apenas em código não descartam publicação aprovada quando o fingerprint continua igual. Falhas no acionamento emitem aviso e permitem tentativa manual; falhas de publicação ficam no workflow Pages separado e não alteram resultados de validação de código.

A publicação manual aceita `source_sha` e `validation_run_id` para repetir uma origem aprovada. Origem vazia seleciona a main atual.

## Releases

Release-please mantém um PR de release com Conventional Commits, manifest e versão Python. O mantenedor faz merge após os checks obrigatórios. O publicador verifica o commit exato da main e cria tag e GitHub Release; tags que apontam para outro commit nunca são movidas.

A aprovação no commit exato pode incorporar jobs de PR com conteúdo equivalente. Assets são reconstruídos no tag e verificados por versão e conteúdo. O envio ao PyPI é um job separado e opcional que usa as mesmas distribuições verificadas. Um `tag` manual existente reconstrói assets; tag vazio atualiza o PR de release. Reexecuções substituem assets de mesmo nome.

Flit lê a versão de `frappe_provisioning/__init__.py`. Antes da 1.0, funcionalidades incrementam a versão minor. Release-please atualiza versão, manifest e changelog.

## Distribuição no PyPI

A distribuição é opcional e permanece desativada nas releases automáticas enquanto `PYPI_PUBLISH_ENABLED=true` não estiver definido nas variáveis do repositório. O nome do projeto é `frappe-provisioning` (`frappe_provisioning` é a forma equivalente normalizada). O Frappe continua instalado e gerenciado pelo Bench, sem dependência de runtime no PyPI.

O job de assets constrói uma vez a partir da tag exata aprovada pelo CI, verifica versão/metadados/conteúdo, envia ao GitHub e preserva as mesmas distribuições como artefato do Actions. O publicador separado baixa somente esse artefato: não faz checkout ou build e é o único job de release com `id-token: write`. A action oficial da PyPA usa OIDC e produz atestados; não há senha PyPI ou token de longa duração configurado.

### Configuração do registro

1. Crie/verifique a conta PyPI do mantenedor e configure autenticação de dois fatores. Propriedade pessoal ou por organização não altera a identidade do publicador GitHub. Um projeto pessoal existente pode ser transferido a uma organização aprovada pelos controles do PyPI.
1. Crie o environment GitHub `pypi`, com revisor e regras de branches/tags para releases confiáveis da main. Crie `testpypi` separadamente se usar esse registro.
1. Em Publishing da conta PyPI, adicione um pending publisher se o projeto não existir, ou configure Publishing no projeto existente:

| Campo               | Valor                 |
| ------------------- | --------------------- |
| Nome do projeto     | `frappe-provisioning` |
| Proprietário GitHub | `DEV-ASSESSORIA-TECH` |
| Repositório         | `frappe-provisioning` |
| Arquivo do workflow | `release.yml`         |
| Environment         | `pypi`                |

TestPyPI possui conta/projeto/publicador próprios em `test.pypi.org`; configure lá o environment `testpypi`. Um pending publisher não reserva o nome. Consulte [criação do publicador](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) e [transferência para organização](https://docs.pypi.org/organization-accounts/actions/project-actions/#transfer-a-project).

### Publicação das distribuições verificadas

Use uma tag de release que contenha esta configuração; tags existentes não são reescritas. A primeira publicação no registro é separada da preparação do workflow.

Na execução manual, escolha **Release**, branch **main**, uma tag existente e `publish_to=testpypi` ou `pypi`. O padrão `none` reconstrói os assets do GitHub sem publicar em registro. O environment selecionado deve aprovar o job. TestPyPI nunca é destino alternativo automático para uma publicação de produção que falhou.

Após configurar o publicador de produção, defina `PYPI_PUBLISH_ENABLED=true` para publicar releases GitHub subsequentes pelo environment `pypi`. Versões existentes são imutáveis: reenviar ao registro causa falha, sem substituir ou ignorar arquivos silenciosamente. Inspecione a distribuição existente e publique outra versão quando houver alteração.

Depois que uma versão existir no registro escolhido, verifique sua instalação num Bench compatível descartável, usando a versão exata e os testes do consumidor incorporado. Instalar o pacote isoladamente não registra o app coordenador nem executa provisionamento.

## Configuração do repositório

1. Fonte Pages: **GitHub Actions**.
1. GitHub App de release restrito ao repositório, com Contents e Pull requests read/write.
1. Variável `RELEASE_APP_ID` e segredo `RELEASE_APP_PRIVATE_KEY`.
1. Proteção da main exigindo **Required checks** com validação atualizada.
1. Actions habilitado. Actions dos workflows permanecem fixadas por SHA.

Jobs de validação usam Contents/Actions somente para leitura. Um job exclusivo da main recebe Actions write para acionar Pages e não executa código do repositório. Código e artefatos de PR não executam em jobs privilegiados de publicação. O comportamento dos workflows no GitHub é verificado por execuções no Actions, além dos testes locais.

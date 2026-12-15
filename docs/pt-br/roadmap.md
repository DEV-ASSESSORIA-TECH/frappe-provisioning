# Roadmap

Cada funcionalidade tem prioridade, estado, dependências e critério de aceite.
P0 é fundamental; P1 amplia a adoção; P2 acrescenta ferramentas operacionais.

| Estado     | Significado                                                                 |
| ---------- | --------------------------------------------------------------------------- |
| Pendente   | Não implementada.                                                           |
| Parcial    | Parcialmente implementada ou aguardando a verificação indicada no critério. |
| Em revisão | Implementada e documentada, aguardando confirmação do mantenedor.           |
| Concluído  | Confirmado somente pelo mantenedor.                                         |

Alterações de estado acompanham alterações de comportamento. Um workflow configurado não comprova uma publicação bem-sucedida.

## Motor

| Funcionalidade                                              | Prioridade | Estado     | Dependências                                | Aceite                                                                                                                                                      |
| ----------------------------------------------------------- | ---------- | ---------- | ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Descoberta de manifests por hooks das aplicações instaladas | P0         | Em revisão | —                                           | Arquivos e diretórios declarados são carregados em ordem determinística; caminhos inválidos causam erro.                                                    |
| Registro extensível de handlers                             | P0         | Em revisão | —                                           | Registros por hooks são carregados; tipos conflitantes e classes inválidas causam erro.                                                                     |
| Plano sem escritas e comparação básica de divergências      | P0         | Em revisão | Descoberta, registro                        | Atributos declarados produzem criação, atualização, nenhuma alteração ou violação sem gravar dados.                                                         |
| Aplicação e verificação posterior de estabilidade           | P0         | Em revisão | Plano                                       | Violações bloqueiam todas as escritas; diferenças após salvar são reportadas.                                                                               |
| Idempotência                                                | P0         | Em revisão | Aplicação                                   | Um segundo plano após aplicação estável não contém escritas.                                                                                                |
| Gerenciamento parcial de campos                             | P0         | Em revisão | Plano                                       | Atributos não declarados são preservados nas atualizações.                                                                                                  |
| IDs declarativos de recursos                                | P0         | Em revisão | Validação dos manifests                     | IDs têm escopo por aplicação e são distintos das chaves de handlers e dos nomes de documentos.                                                              |
| Dependências explícitas                                     | P0         | Em revisão | IDs de recursos                             | Ordenação topológica estável; alvos ausentes e ciclos causam erro antes das leituras dos handlers.                                                          |
| Comparação definida pelo handler                            | P0         | Em revisão | Plano                                       | Planejamento e estabilidade usam o mesmo método de comparação; equivalências escalares existentes são preservadas.                                          |
| Comparação estruturada de JSON                              | P0         | Em revisão | Comparação definida pelo handler            | JSON aninhado respeita tipos, chaves de objetos, listas ordenadas e a distinção ausente/null; somente campos de primeiro nível selecionados são comparados. |
| Planejamento e execução considerando schema                 | P0         | Em revisão | Dependências                                | A validação dependente usa schema planejado; falhas identificam lotes concluídos/atuais e possíveis commits de DDL, sem promessa de atomicidade.            |
| JSON Schema publicado                                       | P1         | Pendente   | Formato dos manifests                       | Editores validam a estrutura contra um schema versionado.                                                                                                   |
| Referências a valores de recursos                           | P1         | Pendente   | IDs, dependências, identidade de documentos | Identificadores gerados são resolvidos sem ordem implícita.                                                                                                 |
| Seleção de manifests                                        | P1         | Pendente   | Descoberta, dependências                    | Seleção explícita preserva a validação das dependências e rejeita pré-requisitos ausentes.                                                                  |
| Perfis de provisionamento                                   | P1         | Pendente   | Seleção de manifests                        | Configurações compartilhadas e de ambiente são compostas deterministicamente.                                                                               |
| Variáveis declarativas                                      | P1         | Pendente   | Validação dos manifests                     | Entradas explícitas, valores das aplicações, ambiente e site têm precedência e validação documentadas.                                                      |
| Relatórios JSON estruturados                                | P1         | Pendente   | Plano, aplicação                            | Saída estável para máquinas inclui erros e recursos instáveis.                                                                                              |
| Aplicação opcional após migrate                             | P2         | Pendente   | Execução considerando schema                | Desativada por padrão; habilitação por site tem tratamento de falhas documentado.                                                                           |
| Exportação de configurações                                 | P2         | Pendente   | Handlers de recursos                        | Exportação sem escritas produz manifests válidos com atributos gerenciados explícitos.                                                                      |

## Políticas e estado

| Funcionalidade                             | Prioridade | Estado     | Dependências                                | Aceite                                                                                                                 |
| ------------------------------------------ | ---------- | ---------- | ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `default`                                  | P0         | Em revisão | Plano                                       | Registros ausentes são criados; os existentes são preservados.                                                         |
| `managed`                                  | P0         | Em revisão | Plano                                       | Registros ausentes são criados; somente atributos declarados diferentes são atualizados.                               |
| `validate`                                 | P0         | Em revisão | Plano                                       | Registros ausentes ou diferentes geram violações sem escritas.                                                         |
| Propriedade dos recursos                   | P1         | Pendente   | Estado persistente                          | Identifica o recurso e sua aplicação declarante; adoção é explícita.                                                   |
| `absent`                                   | P2         | Pendente   | Propriedade                                 | Somente recursos próprios são removidos por APIs nativas validadas.                                                    |
| Política aditiva para coleções             | P2         | Pendente   | Semântica de coleções                       | Avaliada separadamente das estratégias de tabelas filhas; entradas não declaradas são preservadas.                     |
| Reconciliação de alterações pela interface | P1         | Parcial    | Políticas existentes                        | Default preserva e managed sobrescreve os valores declarados; decisões com base em propriedade permanecem indefinidas. |
| Avisos sobre declarações removidas         | P2         | Pendente   | Propriedade                                 | Declarações ausentes geram avisos sem excluir registros.                                                               |
| Avisos sobre registros não gerenciados     | P2         | Pendente   | Propriedade                                 | Registros criados pela interface são reportados sem adoção automática.                                                 |
| Histórico de execuções e auditoria         | P2         | Pendente   | Relatórios estruturados, estado persistente | Execuções e alterações são registradas sem valores sensíveis.                                                          |
| Acompanhamento persistente de divergências | P2         | Pendente   | Propriedade, histórico                      | Divergências são acompanhadas entre execuções sem alterar o site.                                                      |

## Tipos de recurso

| Funcionalidade                                         | Prioridade | Estado     | Dependências                                            | Aceite                                                                                                                                |
| ------------------------------------------------------ | ---------- | ---------- | ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `custom_field`                                         | P0         | Em revisão | ORM, atualização de schema                              | Criação e atualização nativas, atualização de metadados e idempotência passam nos testes de integração.                               |
| `property_setter` para DocType e DocField              | P0         | Em revisão | ORM                                                     | Validação nativa, inferência de tipo e idempotência passam nos testes de integração.                                                  |
| `property_setter` para links, ações e estados          | P1         | Pendente   | Identidade da linha                                     | `row_name` explícito identifica a linha correta.                                                                                      |
| `document`                                             | P0         | Em revisão | Identidade, dependências, normalização de campos Frappe | DocTypes permitidos usam insert/save pelo ORM, permissões, validações e hooks nativos.                                                |
| Busca de documentos por nome ou campos identificadores | P0         | Em revisão | Metadados do documento                                  | Nome, campo único ou combinação de identificadores localizam no máximo um registro; ambiguidades causam erro.                         |
| Normalização de campos Frappe                          | P0         | Em revisão | Metadados dos campos, comparação estruturada de JSON    | Tipos nativos são normalizados para comparação sem confundir tipos JSON ou aplicar estratégias de tabelas filhas implicitamente.      |
| `replace` em tabelas filhas                            | P0         | Em revisão | Document, normalização de campos Frappe                 | Opção explícita define composição e ordem; nomes e campos omitidos das linhas reconhecidas são preservados; omitir não remove linhas. |
| `merge` em tabelas filhas                              | P0         | Em revisão | Document, identidade das linhas                         | Chaves declaradas adicionam ou atualizam linhas; linhas e atributos não declarados são preservados.                                   |
| `append` em tabelas filhas                             | P0         | Em revisão | Document, identidade das linhas                         | Chaves ausentes são adicionadas; linhas existentes não são alteradas.                                                                 |
| `singleton`                                            | P0         | Em revisão | Document, normalização de campos Frappe                 | Singles utilizam APIs nativas de documentos e preservam atributos não declarados.                                                     |
| `role_permission`                                      | P1         | Pendente   | Dependências, APIs nativas de permissões                | Alterações em Custom DocPerm são idempotentes, com validação nativa e atualização de cache.                                           |
| `site_config`                                          | P1         | Pendente   | Política explícita de chaves não sensíveis              | Configurações permitidas são atualizadas idempotentemente; segredos são rejeitados.                                                   |
| `file`                                                 | P2         | Pendente   | Validação de assets da aplicação                        | Arquivos estáticos distribuídos pela aplicação são provisionados idempotentemente por APIs nativas de arquivos.                       |
| Cobertura de Workflow                                  | P1         | Pendente   | Document, tabelas filhas                                | O suporte genérico é avaliado antes de introduzir um handler especializado.                                                           |

## Compatibilidade e infraestrutura

| Funcionalidade                             | Prioridade | Estado     | Dependências                                | Aceite                                                                                                                                           |
| ------------------------------------------ | ---------- | ---------- | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| CI de integração Frappe v16                | P0         | Em revisão | Site descartável                            | Instalação e testes de servidor passam no workflow existente.                                                                                    |
| Matriz de compatibilidade Frappe v15 e v16 | P0         | Em revisão | Classes base e metadados compatíveis        | Instalação limpa, suíte completa e CLI passam nos patches fixados, localmente e nos runners do GitHub.                                           |
| Cobertura de falhas, rollback e CLI        | P0         | Em revisão | Sites descartáveis, testes unitários        | Códigos de saída, encerramento de conexões, rollback de DML e limites de DDL são verificados.                                                    |
| Verificação de pacotes                     | P0         | Em revisão | Flit                                        | Wheel e sdist são construídos; conteúdo, metadados e versões correspondem.                                                                       |
| Compatibilidade semanal com upstream       | P1         | Parcial    | Matriz de integração                        | Workflow configurado; primeira execução remota contra as branches ainda não verificada.                                                          |
| Dependabot                                 | P1         | Em revisão | Manifests de dependências                   | Agrupamento semanal patch/minor, validação da configuração e criação de PRs automáticos são verificados.                                         |
| Automação de releases                      | P1         | Parcial    | CI, GitHub App                              | Workflow e verificações de pacotes implementados; operação do App verificada e validação do ciclo completo de release acompanhada separadamente. |
| Build da documentação Zensical             | P1         | Em revisão | Dependências de documentação                | Build estrito rejeita links internos e âncoras inválidos.                                                                                        |
| Diagramas SVG nativos                      | P2         | Em revisão | Build da documentação                       | Diagramas Mermaid renderizam SVG acessível nos dois idiomas.                                                                                     |
| Navegação e temas da documentação          | P2         | Em revisão | Build da documentação                       | Navegação agrupada preserva URLs; seletor sistema/claro/escuro persiste o tema escolhido.                                                        |
| Documentação manual em inglês e pt-BR      | P1         | Em revisão | Build da documentação                       | Inglês permanece na URL principal; tradução completa em pt-BR tem seletor, cobertura de páginas e validação estrita.                             |
| Publicação no GitHub Pages                 | P1         | Em revisão | Build, CI, configurações                    | Publicação ocorre após CI bem-sucedida; páginas e assets vinculados são verificados por HTTP.                                                    |
| Ativação do repositório                    | P1         | Em revisão | Configurações administrativas e credenciais | Pages, Required checks e App de releases estão ativos sem segredos no controle de versão.                                                        |

## Contrato de document

O contrato implementado, a admissão por hooks, os campos suportados e os limites de schema estão na [referência do recurso](resource-types.md#document).

## Adoção e automação seletiva

O trabalho de adoção da 0.2.0 mantém um pacote e os contratos da 0.1.0. Estado persistente permanece separado.

| Funcionalidade                     | Prioridade | Status    | Aceitação                                                                                                                     |
| ---------------------------------- | ---------- | --------- | ----------------------------------------------------------------------------------------------------------------------------- |
| API de provisionamento incorporado | P1         | In review | Consumidores instalados selecionados e fontes explícitas usam o mesmo motor sem instalar o app.                               |
| Validação seletiva                 | P1         | In review | Alterações apenas de documentação dispensam testes de servidor; alterações apenas de código dispensam builds da documentação. |
| Reutilização por conteúdo          | P1         | In review | Jobs aprovados com entradas idênticas são reutilizáveis por sete dias, inclusive entre PR e merge.                            |
| Publicação seletiva                | P1         | In review | Releases preservam aprovação no commit exato; Pages publica documentação alterada independentemente dos testes de servidor.   |
| Matriz de instalação incorporada   | P1         | In review | Instalação somente pelo wheel funciona no Frappe v15/v16 sem registrar o app.                                                 |

A aceitação local cobre classificação determinística, falhas de verificação pela API, os dois baselines Frappe e os dois modos de adoção. Reutilização PR → merge e publicação aguardam verificação remota; os itens permanecem In review.

## Segurança do provisionamento

Schema e dados preservam a ordem das dependências e as transações do chamador. DDL no MariaDB pode confirmar metadados e escritas anteriores mesmo quando uma alteração falha; não há promessa de compensação automática.

| Funcionalidade                                  | Prioridade | Status     | Aceitação                                                                                                                                                                                                                          |
| ----------------------------------------------- | ---------- | ---------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Permissões de leitura dos recursos de schema    | P0         | Em revisão | Permissões de DocType, registro e campos consultados bloqueiam a leitura antes de valores entrarem no plano.                                                                                                                       |
| Validação do alvo de Property Setter            | P0         | Em revisão | Tipos explícitos não dispensam validação da propriedade; campos-alvo existem no schema das dependências e no momento da escrita.                                                                                                   |
| Alterações de armazenamento por Property Setter | P0         | Em revisão | Propriedades de armazenamento alteram a coluna e os índices reais uma vez por lote; trocas de tipo proibidas e colunas mais estreitas que os valores falham antes das escritas.                                                    |
| Exclusões nativas de Property Setter            | P1         | Em revisão | Em versões do Frappe que apagam Property Setters alheios na criação, um Property Setter de DocType que apagaria os de campo ou de linha falha antes das escritas.                                                                  |
| Verificação final completa das políticas        | P0         | Em revisão | Recursos managed e validate são verificados após todas as escritas, inclusive os inicialmente inalterados; recursos criados pela aplicação são verificados qualquer que seja a política; violações finais impedem o commit do CLI. |
| Diagnóstico de execução parcial                 | P0         | Em revisão | Lotes concluídos e possivelmente parciais permanecem visíveis na falha; escritas executadas não são descritas como commits confirmados; limites de rollback são explícitos no CLI.                                                 |
| Memória limitada no planejamento                | P1         | Em revisão | Ancestrais são compartilhados em vez de copiados; uma cadeia sintética de 2.000 recursos usa menos de 20 MiB no Python 3.11.                                                                                                       |
| Planejamento de DocType futuro                  | P1         | Pendente   | Carregamento estrutural é separado da validação do site antes de suportar DocTypes criados pela mesma execução.                                                                                                                    |

Ownership e adoção explícita permanecem separados destas correções. A execução considerando schema exige testes MariaDB descartáveis que demonstrem metadados e escritas anteriores persistidos após falha de alteração e rollback. Comportamentos de segurança implementados permanecem Em revisão até confirmação do mantenedor.

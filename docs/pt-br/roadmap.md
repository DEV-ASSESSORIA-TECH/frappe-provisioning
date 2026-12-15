# Roadmap

As funcionalidades do produto têm prioridade, estado, dependências e critério de aceite.
Automação do repositório, CI, releases e manutenção da documentação são descritos nos guias de [automação](automation.md) e [desenvolvimento](development.md).
P0 é fundamental; P1 amplia a adoção; P2 acrescenta ferramentas operacionais.

| Estado     | Significado                                                                 |
| ---------- | --------------------------------------------------------------------------- |
| Pendente   | Não implementada.                                                           |
| Parcial    | Parcialmente implementada ou aguardando a verificação indicada no critério. |
| Em revisão | Implementada e documentada, aguardando confirmação do mantenedor.           |
| Concluído  | Confirmado somente pelo mantenedor.                                         |

Alterações de estado refletem a implementação e a confirmação do mantenedor.

## Motor

| Funcionalidade                                              | Prioridade | Estado    | Dependências                                | Aceite                                                                                                                                                      |
| ----------------------------------------------------------- | ---------- | --------- | ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Descoberta de manifests por hooks das aplicações instaladas | P0         | Concluído | —                                           | Arquivos e diretórios declarados são carregados em ordem determinística; caminhos inválidos causam erro.                                                    |
| Registro extensível de handlers                             | P0         | Concluído | —                                           | Registros por hooks são carregados; tipos conflitantes e classes inválidas causam erro.                                                                     |
| Plano sem escritas e comparação básica de divergências      | P0         | Concluído | Descoberta, registro                        | Atributos declarados produzem criação, atualização, nenhuma alteração ou violação sem gravar dados.                                                         |
| Aplicação e verificação posterior de estabilidade           | P0         | Concluído | Plano                                       | Violações bloqueiam todas as escritas; diferenças após salvar são reportadas.                                                                               |
| Idempotência                                                | P0         | Concluído | Aplicação                                   | Um segundo plano após aplicação estável não contém escritas.                                                                                                |
| Gerenciamento parcial de campos                             | P0         | Concluído | Plano                                       | Atributos não declarados são preservados nas atualizações.                                                                                                  |
| IDs declarativos de recursos                                | P0         | Concluído | Validação dos manifests                     | IDs têm escopo por aplicação e são distintos das chaves de handlers e dos nomes de documentos.                                                              |
| Dependências explícitas                                     | P0         | Concluído | IDs de recursos                             | Ordenação topológica estável; alvos ausentes e ciclos causam erro antes das leituras dos handlers.                                                          |
| Comparação definida pelo handler                            | P0         | Concluído | Plano                                       | Planejamento e estabilidade usam o mesmo método de comparação; equivalências escalares existentes são preservadas.                                          |
| Comparação estruturada de JSON                              | P0         | Concluído | Comparação definida pelo handler            | JSON aninhado respeita tipos, chaves de objetos, listas ordenadas e a distinção ausente/null; somente campos de primeiro nível selecionados são comparados. |
| Planejamento e execução considerando schema                 | P0         | Concluído | Dependências                                | A validação dependente usa schema planejado; falhas identificam lotes concluídos/atuais e possíveis commits de DDL, sem promessa de atomicidade.            |
| JSON Schema publicado                                       | P1         | Pendente  | Formato dos manifests                       | Editores validam a estrutura contra um schema versionado.                                                                                                   |
| Referências a valores de recursos                           | P1         | Pendente  | IDs, dependências, identidade de documentos | Identificadores gerados são resolvidos sem ordem implícita.                                                                                                 |
| Seleção de manifests                                        | P1         | Pendente  | Descoberta, dependências                    | Seleção explícita preserva a validação das dependências e rejeita pré-requisitos ausentes.                                                                  |
| Perfis de provisionamento                                   | P1         | Pendente  | Seleção de manifests                        | Configurações compartilhadas e de ambiente são compostas deterministicamente.                                                                               |
| Variáveis declarativas                                      | P1         | Pendente  | Validação dos manifests                     | Entradas explícitas, valores das aplicações, ambiente e site têm precedência e validação documentadas.                                                      |
| Relatórios JSON estruturados                                | P1         | Pendente  | Plano, aplicação                            | Saída estável para máquinas inclui erros e recursos instáveis.                                                                                              |
| Aplicação opcional após migrate                             | P2         | Pendente  | Execução considerando schema                | Desativada por padrão; habilitação por site tem tratamento de falhas documentado.                                                                           |
| Exportação de configurações                                 | P2         | Pendente  | Handlers de recursos                        | Exportação sem escritas produz manifests válidos com atributos gerenciados explícitos.                                                                      |

## Políticas e estado

| Funcionalidade                             | Prioridade | Estado    | Dependências                                | Aceite                                                                                                                 |
| ------------------------------------------ | ---------- | --------- | ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `default`                                  | P0         | Concluído | Plano                                       | Registros ausentes são criados; os existentes são preservados.                                                         |
| `managed`                                  | P0         | Concluído | Plano                                       | Registros ausentes são criados; somente atributos declarados diferentes são atualizados.                               |
| `validate`                                 | P0         | Concluído | Plano                                       | Registros ausentes ou diferentes geram violações sem escritas.                                                         |
| Propriedade dos recursos                   | P1         | Pendente  | Estado persistente                          | Identifica o recurso e sua aplicação declarante; adoção é explícita.                                                   |
| `absent`                                   | P2         | Pendente  | Propriedade                                 | Somente recursos próprios são removidos por APIs nativas validadas.                                                    |
| Política aditiva para coleções             | P2         | Pendente  | Semântica de coleções                       | Avaliada separadamente das estratégias de tabelas filhas; entradas não declaradas são preservadas.                     |
| Reconciliação de alterações pela interface | P1         | Parcial   | Políticas existentes                        | Default preserva e managed sobrescreve os valores declarados; decisões com base em propriedade permanecem indefinidas. |
| Avisos sobre declarações removidas         | P2         | Pendente  | Propriedade                                 | Declarações ausentes geram avisos sem excluir registros.                                                               |
| Avisos sobre registros não gerenciados     | P2         | Pendente  | Propriedade                                 | Registros criados pela interface são reportados sem adoção automática.                                                 |
| Histórico de execuções e auditoria         | P2         | Pendente  | Relatórios estruturados, estado persistente | Execuções e alterações são registradas sem valores sensíveis.                                                          |
| Acompanhamento persistente de divergências | P2         | Pendente  | Propriedade, histórico                      | Divergências são acompanhadas entre execuções sem alterar o site.                                                      |

## Tipos de recurso

| Funcionalidade                                         | Prioridade | Estado    | Dependências                                            | Aceite                                                                                                                                |
| ------------------------------------------------------ | ---------- | --------- | ------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `custom_field`                                         | P0         | Concluído | ORM, atualização de schema                              | Criação e atualização nativas, atualização de metadados e idempotência passam nos testes de integração.                               |
| `property_setter` para DocType e DocField              | P0         | Concluído | ORM                                                     | Validação nativa, inferência de tipo e idempotência passam nos testes de integração.                                                  |
| `property_setter` para links, ações e estados          | P1         | Pendente  | Identidade da linha                                     | `row_name` explícito identifica a linha correta.                                                                                      |
| `document`                                             | P0         | Concluído | Identidade, dependências, normalização de campos Frappe | DocTypes permitidos usam insert/save pelo ORM, permissões, validações e hooks nativos.                                                |
| Busca de documentos por nome ou campos identificadores | P0         | Concluído | Metadados do documento                                  | Nome, campo único ou combinação de identificadores localizam no máximo um registro; ambiguidades causam erro.                         |
| Normalização de campos Frappe                          | P0         | Concluído | Metadados dos campos, comparação estruturada de JSON    | Tipos nativos são normalizados para comparação sem confundir tipos JSON ou aplicar estratégias de tabelas filhas implicitamente.      |
| `replace` em tabelas filhas                            | P0         | Concluído | Document, normalização de campos Frappe                 | Opção explícita define composição e ordem; nomes e campos omitidos das linhas reconhecidas são preservados; omitir não remove linhas. |
| `merge` em tabelas filhas                              | P0         | Concluído | Document, identidade das linhas                         | Chaves declaradas adicionam ou atualizam linhas; linhas e atributos não declarados são preservados.                                   |
| `append` em tabelas filhas                             | P0         | Concluído | Document, identidade das linhas                         | Chaves ausentes são adicionadas; linhas existentes não são alteradas.                                                                 |
| `singleton`                                            | P0         | Concluído | Document, normalização de campos Frappe                 | Singles utilizam APIs nativas de documentos e preservam atributos não declarados.                                                     |
| `role_permission`                                      | P1         | Pendente  | Dependências, APIs nativas de permissões                | Alterações em Custom DocPerm são idempotentes, com validação nativa e atualização de cache.                                           |
| `site_config`                                          | P1         | Pendente  | Política explícita de chaves não sensíveis              | Configurações permitidas são atualizadas idempotentemente; segredos são rejeitados.                                                   |
| `file`                                                 | P2         | Pendente  | Validação de assets da aplicação                        | Arquivos estáticos distribuídos pela aplicação são provisionados idempotentemente por APIs nativas de arquivos.                       |
| Cobertura de Workflow                                  | P1         | Pendente  | Document, tabelas filhas                                | O suporte genérico é avaliado antes de introduzir um handler especializado.                                                           |

<a id="compatibilidade-e-infraestrutura"></a>

## Compatibilidade e garantias de execução

| Funcionalidade                           | Prioridade | Estado    | Dependências                         | Aceite                                                                                                                                                              |
| ---------------------------------------- | ---------- | --------- | ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Compatibilidade Frappe v15 e v16         | P0         | Concluído | Classes base e metadados compatíveis | Instalação limpa, provisionamento e CLI funcionam nas duas versões suportadas do Frappe, nos modos app e biblioteca incorporada.                                    |
| Tratamento de falhas e transações no CLI | P0         | Concluído | Diagnóstico de execução              | Códigos de saída distinguem violações e instabilidade; conexões são encerradas na falha; rollback de DML e limites de DDL do MariaDB seguem o contrato documentado. |

## Contrato de document

O contrato implementado, a admissão por hooks, os campos suportados e os limites de schema estão na [referência do recurso](resource-types.md#document).

<a id="adocao-e-automacao-seletiva"></a>

## Adoção

Um pacote oferece o app instalado e a biblioteca incorporada. Estado persistente permanece separado.

| Funcionalidade                     | Prioridade | Estado    | Aceite                                                                                                                                                                                      |
| ---------------------------------- | ---------- | --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| API de provisionamento incorporado | P1         | Concluído | Consumidores instalados selecionados e fontes explícitas usam o mesmo motor. Instalação somente pelo wheel funciona no Frappe v15/v16 sem registrar o app Provisioning no Bench ou no site. |

## Segurança do provisionamento

Schema e dados preservam a ordem das dependências e as transações do chamador. DDL no MariaDB pode confirmar metadados e escritas anteriores mesmo quando uma alteração falha; não há promessa de compensação automática.

| Funcionalidade                                  | Prioridade | Status    | Aceitação                                                                                                                                                                                                                          |
| ----------------------------------------------- | ---------- | --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Permissões de leitura dos recursos de schema    | P0         | Concluído | Permissões de DocType, registro e campos consultados bloqueiam a leitura antes de valores entrarem no plano.                                                                                                                       |
| Validação do alvo de Property Setter            | P0         | Concluído | Tipos explícitos não dispensam validação da propriedade; campos-alvo existem no schema das dependências e no momento da escrita.                                                                                                   |
| Alterações de armazenamento por Property Setter | P0         | Concluído | Propriedades de armazenamento alteram a coluna e os índices reais uma vez por lote; trocas de tipo proibidas e colunas mais estreitas que os valores falham antes das escritas.                                                    |
| Exclusões nativas de Property Setter            | P1         | Concluído | Em versões do Frappe que apagam Property Setters alheios na criação, um Property Setter de DocType que apagaria os de campo ou de linha falha antes das escritas.                                                                  |
| Verificação final completa das políticas        | P0         | Concluído | Recursos managed e validate são verificados após todas as escritas, inclusive os inicialmente inalterados; recursos criados pela aplicação são verificados qualquer que seja a política; violações finais impedem o commit do CLI. |
| Diagnóstico de execução parcial                 | P0         | Concluído | Lotes concluídos e possivelmente parciais permanecem visíveis na falha; escritas executadas não são descritas como commits confirmados; limites de rollback são explícitos no CLI.                                                 |
| Memória limitada no planejamento                | P1         | Concluído | Ancestrais são compartilhados em vez de copiados; uma cadeia sintética de 2.000 recursos usa menos de 20 MiB no Python 3.11.                                                                                                       |
| Planejamento de DocType futuro                  | P1         | Pendente  | Carregamento estrutural é separado da validação do site antes de suportar DocTypes criados pela mesma execução.                                                                                                                    |

Ownership e adoção explícita permanecem separados destas correções. A execução considerando schema exige testes MariaDB descartáveis que demonstrem metadados e escritas anteriores persistidos após falha de alteração e rollback.

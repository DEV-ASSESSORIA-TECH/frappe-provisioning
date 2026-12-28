# Automação do repositório

Esta página resume as verificações e publicações deste repositório. Para automatizar o provisionamento no seu próprio app, consulte [integração CI/CD](ci-cd-integration.md).

## CI

PRs e pushes na main executam um classificador leve de mudanças e a verificação final **Required checks**. As verificações de código cobrem lint, testes unitários, pacotes e integração Frappe v15/v16; as de documentação cobrem formatação, traduções, links e builds nos dois idiomas.

Somente os grupos afetados são executados. Conteúdo equivalente pode reaproveitar verificações bem-sucedidas, conferidas pela API do GitHub, por até sete dias; evidência ausente ou não verificável exige nova execução. As verificações semanais e o disparo manual com `force_full` executam todos os grupos.

A CI também verifica o relatório JUnit: erros, falhas, relatório ausente ou nenhuma execução não são aprovados mesmo quando o comando nativo retorna código 0.

### Verificação de atualização

O job **Upgrade** provisiona um site com a última versão publicada, migra para a nova e compara os documentos provisionados, os campos personalizados, o ownership e o histórico. A versão nova também não pode ter nada a gravar. Ele roda na PR de release, em PRs que alteram a própria verificação, semanalmente e em disparos manuais. Um push na main não o repete: espere a aprovação dele antes do merge de uma release.

### Cobertura de testes

Os jobs do Frappe v15 e v16 e os testes que rodam sem o Frappe medem a cobertura do código Python, e o job **Coverage** a envia ao [Codecov](https://codecov.io/gh/DEV-ASSESSORIA-TECH/frappe-provisioning), que a mostra num comentário da PR. Ela é informativa e nunca reprova a CI. Testes reaproveitados contribuem com a cobertura da execução que os rodou; assim, um push na main a envia mesmo quando nenhum teste roda de novo. As execuções semanais não a enviam.

O envio não usa token: o repositório é público e a organização o dispensa. A configuração é compartilhada pelos repositórios da organização e fica no Codecov (Settings → Global YAML), não num `codecov.yml`.

## Releases e PyPI

Conventional Commits alimentam uma PR automática com a versão e o changelog. O merge dessa PR dispara a CI no commit final da main e, depois, um único workflow de release: criação da tag e GitHub Release, build e verificação dos pacotes e publicação no PyPI. Cada push na main atualiza a PR de release, para que a verificação de atualização cubra o código atual. Fora essa verificação, a PR de release pula todos os grupos de validação quando altera apenas o changelog, a versão do manifest de release e a atribuição de `__version__`; qualquer outra alteração é validada normalmente. O commit final da main valida o pacote antes de o Release publicar; os testes unitários e de servidor só rodam de novo quando não há validação equivalente dos últimos sete dias, pois a atribuição da versão não os afeta.

GitHub e PyPI recebem o mesmo wheel e pacote-fonte verificados. O PyPI utiliza Trusted Publishing, sem token de API armazenado. Uma verificação malsucedida bloqueia a publicação; tags existentes nunca são movidas. O disparo manual permite recuperar uma release existente.

## Documentação

A aprovação da documentação dispara a publicação do site independentemente dos testes de servidor. Um site sem alterações não é publicado novamente, e um build antigo não substitui documentação mais recente. A publicação verifica páginas e assets referenciados por HTTP.

Os fontes em inglês e português são mantidos juntos. Os endereços das páginas existentes permanecem estáveis.

## Acompanhar execuções

Consulte [GitHub Actions](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/actions) para resultados das verificações e logs de publicação, e [Releases](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/releases) para versões e pacotes publicados.

A publicação da documentação aceita verificações aprovadas reaproveitadas de uma PR mesmo quando o job de build é ignorado. Continua exigindo aprovação bem-sucedida de documentação na main e não dispara após cancelamento.

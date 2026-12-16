# Automação do repositório

Esta página resume as verificações e publicações deste repositório. Para automatizar o provisionamento no seu próprio app, consulte [integração CI/CD](ci-cd-integration.md).

## CI

PRs e pushes na main executam um classificador leve de mudanças e a verificação final **Required checks**. As verificações de código cobrem lint, testes unitários, pacotes e integração Frappe v15/v16; as de documentação cobrem formatação, traduções, links e builds nos dois idiomas.

Somente os grupos afetados são executados. Conteúdo equivalente pode reaproveitar verificações bem-sucedidas, conferidas pela API do GitHub, por até sete dias; evidência ausente ou não verificável exige nova execução. As verificações semanais e o disparo manual com `force_full` executam todos os grupos.

A CI também verifica o relatório JUnit: erros, falhas, relatório ausente ou nenhuma execução não são aprovados mesmo quando o comando nativo retorna código 0.

## Releases e PyPI

Conventional Commits alimentam uma PR automática com a versão e o changelog. O merge dessa PR dispara a CI no commit final da main e, depois, um único workflow de release: criação da tag e GitHub Release, build e verificação dos pacotes e publicação no PyPI. A própria PR de release pula todos os grupos de validação quando altera apenas o changelog, a versão do manifest de release e a atribuição de `__version__`; qualquer outra alteração é validada normalmente. O commit final da main é sempre validado por completo antes de o Release publicar.

GitHub e PyPI recebem o mesmo wheel e pacote-fonte verificados. O PyPI utiliza Trusted Publishing, sem token de API armazenado. Uma verificação malsucedida bloqueia a publicação; tags existentes nunca são movidas. O disparo manual permite recuperar uma release existente.

## Documentação

A aprovação da documentação dispara a publicação do site independentemente dos testes de servidor. Um site sem alterações não é publicado novamente, e um build antigo não substitui documentação mais recente. A publicação verifica páginas e assets referenciados por HTTP.

Os fontes em inglês e português são mantidos juntos. Os endereços das páginas existentes permanecem estáveis.

## Acompanhar execuções

Consulte [GitHub Actions](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/actions) para resultados das verificações e logs de publicação, e [Releases](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/releases) para versões e pacotes publicados.

A publicação da documentação aceita verificações aprovadas reaproveitadas de uma PR mesmo quando o job de build é ignorado. Continua exigindo aprovação bem-sucedida de documentação na main e não dispara após cancelamento.

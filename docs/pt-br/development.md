# Contribuição

As convenções, instalação de desenvolvimento e instruções de testes ficam no [guia de contribuição no repositório](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/blob/main/CONTRIBUTING.md).

Para estender os handlers ou integrar a biblioteca, consulte [arquitetura](architecture.md) e [API Python](api.md).

A aceitação de ownership/histórico usa sites descartáveis com app e consumidor somente pelo wheel com backend externo durável. Cobre rollback independente, DDL real falho, permissões, exceções nativas, paginação e encerramento de processo separado. Consultas de histórico não recuperam estado; a próxima mutação sob lock registra a interrupção, enquanto recuperar reservas continua explícito.

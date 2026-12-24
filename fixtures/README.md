# Fixture della Fase 0

Il backend usa un database SQLite temporaneo e vuoto per ogni test che richiede
persistenza. I test frontend generano le risposte di salute in memoria. In questa
fase la shell parte vuota e i dati dimostrativi sono confinati ai test.

## Fixture della Fase 1B

Il dataset riproducibile di Inbox è in `backend/app/fixtures/inbox_demo.json` e viene
caricato soltanto su richiesta. Contiene email, issue, una nota e una revisione
inventate. Le prove degli errori del classificatore e delle istruzioni ostili
usano varianti sintetiche generate nei test.

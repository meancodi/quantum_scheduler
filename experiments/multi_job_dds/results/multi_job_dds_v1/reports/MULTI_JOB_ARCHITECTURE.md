# Multi-job architecture

Each job owns an independent replayed DDS state and action sequence. A single discrete-event quantum queue is serialized with 10 microseconds per shot and 20 milliseconds per submission. Classical actions reserve fixed processors and measured worker-memory estimates; they may overlap quantum execution and release resources at completion.

The replay model is not real concurrent execution. Every action records its source trace identity and measured isolated worker duration.
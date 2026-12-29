# JPA, QueryDSL, and SQL Rules

## Table of contents

- [Domain and JPA models](#domain-and-jpa-models)
- [JPA Entities and relationships](#jpa-entities-and-relationships)
- [Repositories and query tools](#repositories-and-query-tools)
- [QueryDSL](#querydsl)
- [SQL](#sql)

## Domain and JPA models

### Keep business behavior separate from JPA storage

**MUST**

Treat a JPA Entity as a DB-mapped data representation. Business decisions, calculations, business state-transition rules, and DTO interpretation belong outside it.

A plain business object is needed only when there is actual business meaning or behavior to model. Simple storage and lookup can use service and repository DTOs; do not create a domain twin for every table. Do not introduce a combined behavioral Domain/JPA model as a CRUD shortcut or assume a legacy schema by default.

### Keep the public repository contract independent of JPA

**MUST**

Expose a Java repository interface whose inputs and results are public repository DTOs or standard Java values. It must not extend JpaRepository or expose EntityManager, JPA Entities, QueryDSL types, or provider-specific rows.

One JPA implementation owns database access and Entity conversion. It may compose a Spring Data interface for actual CRUD or use an appropriate query tool directly. Reuse the framework's generated access code instead of implementing it again.

Construct public DTOs from values inside that implementation. Use a separate Mapper only for a distinct conversion responsibility or repeated mapping. Do not add another Adapter or forwarding Service over the same contract.

Use the concrete type names in [Java naming](object-and-method-style.md#naming).

## JPA Entities and relationships

### Use ordinary JPA data construction and access

**MUST**

Give JPA its required protected no-argument constructor. Allow value-based construction and simple getters/setters for the storage role. Entity accessors only read or assign values; they do not decide business policy or interpret DTOs.

The repository implementation loads an Entity, applies already-decided values, and lets the transaction persist the result. Services use the public repository contract rather than manipulating Entity fields.

With field access, JPA does not require setters. Create an Entity with prepared values for insertion. For ordinary updates, simple assignment to a managed Entity is sufficient; do not force an Entity rebuild or an UPDATE query merely to avoid a setter.

Spring Data save selects persist or merge according to new-state detection. Rebuilding a partial Entity and merging it is not a PATCH operation: omitted state can overwrite existing values. Choose a direct UPDATE for a concrete query requirement, using the bulk-DML guidance below. Do not establish several update strategies or field-by-field enforcement machinery as a style prerequisite.

### Avoid generated behavior that weakens JPA entities

**MUST NOT**

Do not use the following on a JPA Entity:

- `@Data`
- A public no-argument or public all-arguments constructor
- A class-level builder
- Automatic `toString()`
- Lombok-generated `@EqualsAndHashCode`
- Jackson annotations for API serialization

### Model required relationships with explicit lazy loading

**MUST**

Do not turn every foreign key into an object relationship. Declare a relationship only when actual traversal is needed within the same Aggregate and lifecycle boundaries align. Use explicit `FetchType.LAZY` by default for relationships, including `ManyToOne` and `OneToOne`.

Do not hide N+1 behavior with EAGER loading. Resolve it according to the Use Case with an appropriate fetch join, EntityGraph, QueryDSL projection, Query Repository, or batch fetch, and inspect the generated SQL. Reference another business owner's Aggregate by identifier by default.

Disable Open Session in View (`spring.jpa.open-in-view=false`) in the base work item, so a lazy access outside the Use Case transaction fails fast instead of silently stretching the persistence context across the web layer; load what the Use Case needs inside its own boundary.

### Use cascading only for owned lifecycles

**MUST**

Use cascading and `orphanRemoval` only when the parent genuinely owns the child's lifecycle. Do not use `CascadeType.ALL` for convenience between independent Aggregates.

### Keep persistence relationships consistent inside the implementation

**MUST**

Use bidirectional JPA relationships only when both traversal directions are actually needed. Keep both sides consistent in the persistence implementation while constructing or assigning storage state.

Expose public repository results as data values, not mutable Entity collections. Do not require an Entity add/remove business method, a relationship helper class, or a generic association framework to satisfy the mapping.

### Define entity equality only for a real need

**MUST**

Implement JPA Entity equality explicitly only for a real need such as use as a Set element or Map key, while accounting for proxies, pre- and post-persistence identifiers, and hash stability. Do not base equality unconditionally on a database-generated nullable identifier. A JpaEntity with no special need should retain reference identity. Use a stable Domain identifier for Domain Entity equality when required, and value equality for Value Objects.

## Repositories and query tools

### Keep repositories focused on persistence

**MUST**

Treat a repository as a persistence boundary for lookup and storage. Its contract stays the [DTOs and standard values](#keep-the-public-repository-contract-independent-of-jpa) defined above, also when the stored data backs a business object. It must not perform:

- Role or authorization composition
- State-transition, approval, discount, or refund decisions
- Controller Response construction
- A mixture of provider calls and database persistence
- Hidden partial commits within the overall business transaction

### Separate complex reads when responsibilities differ

**SHOULD**

Separate a `...QueryRepository` when a complex query's result and reason to change materially differ from the repository's ordinary lookup and storage. Do not create both a formal Command Repository and Query Repository for a simple domain.

### Query through entities, and use native SQL only when they cannot

**MUST**

Write every query against entities, with the simplest tool that states it clearly.

| Purpose | Default choice |
|---|---|
| Single lookup by identifier, save or delete, short fixed conditions | Spring Data JPA: a derived method, or JPQL in `@Query` |
| Optional search criteria, dynamic filters, sorting and pagination, joins and aggregation | QueryDSL JPA with `JPAQueryFactory` |

Native SQL, which includes QueryDSL SQL and `JPASQLQuery`, is for two cases: JPQL and QueryDSL JPA have no syntax for what the query must do, or the entity query returns or stores a different result on the supported database. A long statement or many joins is not one of them. An entity query names attributes, so a renamed column is fixed once in the mapping and a removed attribute fails at compile time or at startup; a native statement carries table and column names as text that only running it checks.

Record each native query with its reason, in the list the project keeps for them or, when it keeps none, in a comment on the query, so that a reader can tell why the entity query was not used.

### Prefer composition for QueryDSL repositories

**MUST NOT**

Do not require every QueryDSL implementation to extend `QuerydslRepositorySupport`. Use composition with `JPAQueryFactory` by default when the project has no different established standard.

### Guard concurrent changes to a row in the write itself

**MUST**

When two requests can change the same row and the write depends on values that were read, make the comparison part of the write. Reading, comparing in Java, and then writing unconditionally lets both requests pass the comparison.

| Guard | Use when | A conflict shows as |
|---|---|---|
| `@Version` on the JPA Entity | Any concurrent change to the row must conflict, and the row is changed by loading the Entity and assigning values | An optimistic-locking failure at flush |
| Conditional UPDATE whose `WHERE` repeats the state the decision read | The decision depends on particular columns, such as "still unredeemed" or "amount unchanged", or the table cannot take a version column | Zero affected rows |
| Row lock (`PESSIMISTIC_WRITE`) | The decision needs several statements to stay consistent, and the lock is short and never held across an external call | Waiting, then a lock timeout |

Use one guard for one piece of state. Give the conflict a business meaning in the service: the same request arriving twice, a lost race that must fail, or a retry. For a conditional UPDATE, the repository contract returns whether the row changed. For `@Version`, flush inside the repository implementation when the conflict must surface inside the use case rather than at commit. A conditional UPDATE is a direct UPDATE, so the rule below still applies to it. [Examples](examples.md#business-rule-and-guarded-write) shows a conditional UPDATE.

### Make bulk update behavior and bypassed rules explicit

**MUST**

Direct QueryDSL/JPQL UPDATE and native DML do not synchronize already-managed Entity state automatically. JPQL bulk updates also bypass automatic optimistic version checks. Business decisions must already have been made before persistence. Use them only for an explicit reason such as large-scale operations, Batch, migration, existing-SQL compatibility, or the conditional single-row guard above. Track the following in code and tests:

- Bypassed Domain rules and allowed states
- Transaction scope
- Persistence-context flush, clear, and synchronization behavior
- Re-execution and idempotency
- Expected and actual affected-row counts

## QueryDSL

### Limit nullable predicates to simple optional filters

**MUST**

Permit a nullable `BooleanExpression` helper only for a simple optional `AND` condition inside an infrastructure query adapter.

```java
private BooleanExpression cityCodeEquals(final String cityCode) {
    if (cityCode == null || cityCode.isBlank()) {
        return null;
    }

    return member.cityCode.eq(cityCode);
}
```

Do not extend this convention into permission for `null` returns in the Domain, Application, or general Repository code. When the project uses nullness annotations, mark the nullable return semantics.

### Compose authorization scopes and complex conditions explicitly

**MUST**

Represent complex OR groups, parenthesized conditions, authorization Scopes, and empty collections with a `BooleanBuilder`, explicit Predicate composition, or a Scope type. Do not convert an empty authorization range to `null` and accidentally perform an unrestricted query. A Predicate helper may handle value presence, SQL comparison, date ranges, and search escaping; it must not interpret roles, access sessions, query a Repository, or call an external service.

### Keep QueryDSL types inside infrastructure

**MUST NOT**

Do not expose Q-types, `BooleanExpression`, or QueryDSL annotations through Domain or Application contracts. Do not create a global `QueryDslUtils` or universal Predicate builder that accepts Q-types from other business areas.

### Use explicit query results and stable pagination

**MUST**

Receive a complex query in a typed internal QueryRow or projection, not Object[], a raw Map, or a partially initialized Entity. Publish a repository ResultDto constructed from values. A plain DTO projection may be used directly when no internal representation is needed. Do not attach @QueryProjection to a public application or repository DTO.

Use stable ordering and a tie-breaking identifier for pagination. Map client-provided sort strings to query paths through an allowlist. Separate a count query when it need not repeat joins from the data query, and verify duplicate rows and in-memory pagination caused by fetch joins against the actual SQL.

## SQL

### Keep native SQL in the repository implementation that runs it

**MUST**

Write a native statement in the repository implementation that runs it, as a text block where the Java version has them, beside the code that binds its parameters and maps its rows. Do not load a query from a separate `.sql` resource: read apart from its parameters and row mapping it drifts from them, and a search for the query's callers ends at a file name. Schema and data-migration scripts are files by nature; this rule is about the queries the application runs.

### Make SQL inputs and results explicit

**MUST**

- Do not use `SELECT *`.
- Declare returned columns and QueryRow aliases explicitly.
- Do not concatenate external input into SQL strings; prefer meaningful named parameters.
- Qualify column ownership when several tables are involved.
- Do not rely on default database ordering, and add a tie-breaking identifier for pagination.
- Express a date range as `start <= value < end` where practical.
- Distinguish `NULL`, empty string, zero, and Y/N semantics.
- Do not maintain status codes and business literals independently across several SQL statements.
- Do not retain commented-out historical SQL.

### Document complex SQL contracts and ownership

**MUST**

Make the owning business area, purpose, read and write tables, result-row meaning, database-specific syntax, time-zone and period boundaries, deduplication, null handling, actual compatibility rationale, when applicable, and related tests traceable for complex or database-specific SQL. Do not copy a verbose comment template onto every query; document only information that code and tests do not reveal.

For write SQL, make the owned tables, allowed states, expected row count, re-execution safety, follow-up behavior, and persistence-context handling explicit.

### Respect each business area's table ownership

**MUST NOT**

Do not modify tables owned by another business area. Keep cross-area read SQL in a read-only query implementation; translate any internal QueryRow into its public repository result. Ownership of that result contract does not transfer ownership of source-data meaning or write authority.

### Verify database-specific queries on the supported database

**SHOULD**

Verify database-specific syntax and complex queries against the actual supported database for:

- Empty results, NULL values, duplicates, and period boundaries
- Stable sorting and pagination
- Result equivalence with existing SQL
- Affected-row counts for bulk operations
- Execution plans and performance criteria at a representative scale

Do not treat passing H2 tests as proof of production-database behavior specific to CUBRID, PostgreSQL, Oracle, or another database.

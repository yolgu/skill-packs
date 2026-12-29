---
name: development-checklist
description: Decision questions for judging whether code is good code in any project, grouped by kind of change (common, API, data, external calls and async, security and privacy, forms, screens, deployment and operations). Use when designing, planning, or reviewing a change to code, data, or a screen and you need to find what has not been decided or considered yet. Do not use for work that changes no code or product behavior.
---

# Development Checklist

Decision questions for judging whether code is good code, in any project, grouped by the kind of change they concern.

## Common

Applies to any code.

- [ ] **Behavior and scope**: What must this code do, and what will it deliberately not do?
- [ ] **Responsibility and ownership**: Where does each rule, fact, and state change belong?
- [ ] **Naming**: Do names reveal role and meaning?
- [ ] **Complexity and abstraction**: Is this more complex than the current problem needs, and does each abstraction represent a real concept?
- [ ] **Duplication**: Is the same knowledge kept in more than one place?
- [ ] **Comments and documentation**: Do comments state the reasons the code cannot state itself, and do documents reflect the changed usage?
- [ ] **Relation to what exists**: When an existing feature, screen, or piece of data does the same job, will this reuse it as is, only match its form, or build something new?
- [ ] **Other usages**: What other code and callers share what is changing, and will each change with it or stay as is?
- [ ] **Compatibility**: Which behaviors that current users rely on must be kept, and is it enough for older versions not to break, or must they also show the new feature?
- [ ] **Permissions**: Who can do what to which objects and fields?
- [ ] **Input boundaries**: Where is external input validated, and how does it enter queries, paths, and logs?
- [ ] **Failure classification**: What failures can happen, and how are failures caused by the user or input separated from failures caused by the system?
- [ ] **Failures users see**: For each failure, what is shown and what is the next action?
- [ ] **Logs and alerts**: Which failures are recorded where and at what level, and how will anyone find out?
- [ ] **Duplicate requests**: What happens when the same request arrives twice?
- [ ] **Verification**: What confirms the normal flows and failure paths, and what shows that behavior is the same before and after the change?
- [ ] **Test quality**: Do tests catch real failures and check behavior rather than implementation?
- [ ] **Rollback**: How is this undone if something goes wrong, and which changes cannot be undone?

## API

When creating or changing an API.

- [ ] **Resources and methods**: Do URLs represent resources, and do methods and status codes match their meaning?
- [ ] **Field meaning**: What does each request and response field mean, and how do a missing field, null, and an empty value differ?
- [ ] **Field change rules**: Which fields may clients write, and how are server-set fields and unknown fields handled?
- [ ] **Value formats**: In what format are dates and times, amounts, identifiers, and enums exchanged, and what happens when an enum gains a value?
- [ ] **Error format**: What are the error body format and the list of error codes, and do they avoid exposing internal details?
- [ ] **Contract changes**: Who uses this API, do existing clients break, and if so is the path a new field, a new version, or ending support?
- [ ] **Lists**: What are the paging method, size limit, sorting, and filtering?
- [ ] **Concurrent updates**: What happens when the same resource is updated at the same time, and how does a client learn of the conflict?
- [ ] **Long-running work**: How does a request that cannot finish right away respond, and how is progress reported?
- [ ] **Request limits**: How are input size, request counts, and costly operations limited?

## Data

When changing stored data or a schema.

- [ ] **Transactions**: Where are the transaction boundaries, what state remains after a partial failure, and is slow work kept out of them?
- [ ] **Last line of defense**: What enforces consistency (unique constraint, conditional update, lock)?
- [ ] **Existing storage constraints**: Do the values to store fit the real schema's type, length, character set, and required conditions, and what happens if they do not?
- [ ] **Multiple write paths**: Which paths change the same data, and whose value wins?
- [ ] **Queries and indexes**: Does the query count stay flat as data grows, are there indexes matching conditions and sort order, and was this checked at a realistic data size?
- [ ] **Schema changes**: Can the schema change run alongside older code, and does it avoid blocking the table for long?
- [ ] **Migration and backfill**: How is existing data moved or filled, can it run in batches, rerun, and be undone, and does existing data satisfy new constraints?
- [ ] **Deletion and retention**: Is this a hard delete or a soft delete, what happens to linked files and the retention period, and how much will the data grow?
- [ ] **Backup and recovery**: How is data deleted or overwritten by mistake restored, and has recovery actually been tried?

## External Calls and Async

When calling an external service or running asynchronous work.

- [ ] **Timeouts and retries**: Does every call have a timeout, which failures are retried at which layer and how many times, and what is the state when the result is unknown?
- [ ] **External failures**: When the other side is slow or failing, does the feature degrade and keep working, and how are call quotas and queue sizes kept?
- [ ] **External response validation**: How are values received from outside validated, and how are response size and redirects limited?
- [ ] **State reconciliation**: If only one of an internal save and an external call or message publish succeeds, how are they brought back in line?
- [ ] **Real behavior checks**: How are the external service's real responses and limits checked, how much is replaced by fakes, and how are slowness and errors tested?
- [ ] **Message handling**: What happens when the same message arrives twice or out of order, and where do messages that can never be processed end up?
- [ ] **Scheduled jobs**: What happens when runs overlap across instances or stop midway, and how are per-target failures isolated?
- [ ] **Request tracing**: How is a request followed across services and asynchronous steps?

## Security and Privacy

When handling authentication, personal data, files, or content from outside.

- [ ] **Authentication**: How are login, tokens, and sessions handled for storage location, expiry, revocation, and retry limits?
- [ ] **Personal data**: What is collected and why, how are masking, access records, retention, and deletion handled, and is it kept out of logs and messages?
- [ ] **Encryption**: How is sensitive data protected in transit and at rest, and how are keys managed?
- [ ] **Files**: How are file type, size, storage location, and access permissions handled?
- [ ] **Untrusted content**: How are SSRF and XSS from user-supplied URLs or HTML prevented?
- [ ] **Browser protections**: How are CORS, CSRF, and security headers set, and why was any default changed?
- [ ] **Safe defaults**: Do default settings lean safe, and are debug features and admin paths kept out of production?
- [ ] **Dependencies**: Is each new dependency really needed and trustworthy, and how are vulnerabilities tracked?
- [ ] **Abuse**: What harm follows if a normal feature is abused through repetition or automation, and how is that prevented?
- [ ] **Audit trail**: Which changes and security events record who did what and when?

## Forms and Input

When creating or changing a screen that takes user input.

- [ ] **Validation ownership**: What does on-screen guidance validate, what does the server decide, and does the server check again?
- [ ] **Input assistance**: Are labels and hints, input types, and autocomplete right, and does the form avoid asking again for values it already has and accept harmless format differences such as spaces or hyphens?
- [ ] **Error timing and placement**: When and where are errors shown, how are multiple errors gathered, and where does focus move?
- [ ] **Error wording**: Does the message say what went wrong and how to fix it?
- [ ] **Server error mapping**: How are server errors split into field errors and whole-form errors?
- [ ] **Submit behavior**: How are duplicate submits while pending, keeping input after failure, what happens after success, warning on leaving, and confirming a hard-to-undo submit handled?

## Screens

When creating or changing a screen.

- [ ] **Screen states**: How are initial, loading, empty, success, failure, and retry shown?
- [ ] **State ownership**: Who owns each piece of state (derived value, local, form, URL, server cache, device storage, global)?
- [ ] **Separating view and logic**: Does the screen focus on display with rules and data access outside it, and does data flow in one direction?
- [ ] **Data after changes**: How is on-screen data brought up to date after a change, and how is an immediately applied change rolled back if it fails?
- [ ] **Overlapping requests and cleanup**: Can a late response overwrite a newer result, and are requests and subscriptions cleaned up when leaving the screen?
- [ ] **Entry paths**: How does it behave for a shared link, refresh, back navigation, missing permission, and a target that does not exist?
- [ ] **Account switching**: What is cleared on logout and account switch?
- [ ] **Content variation**: Does the screen hold up with long text, empty fields, translations, and locale formats?
- [ ] **Screen size**: Is it usable on small screens, with touch, and when zoomed?
- [ ] **Risky actions**: Can actions such as deleting be confirmed or undone?
- [ ] **Accessibility**: How are meaningful structure and names, keyboard, focus, contrast, and reliance on color handled?
- [ ] **Screen performance**: How quickly does it respond with large lists and slow networks, and against what measure?

## Deployment and Operations

Safety of the code when it is deployed and running.

- [ ] **Version coexistence**: Does it work while old and new versions run together and after rolling back, when changing a data or message format does the reader go first, and when is the old way removed?
- [ ] **Installed clients**: Does it stay compatible with clients already installed, and is a forced update needed?
- [ ] **Configuration and secrets**: Where do per-environment values and secrets live, and what happens when a value is missing?
- [ ] **Replaceable processes**: Is it safe to run several instances and to restart or replace any at any time, without relying on local state, and does in-flight work finish?
- [ ] **Observability**: How are latency, traffic, errors, and saturation watched, and which symptoms trigger alerts?
- [ ] **Load**: How far have the expected load and data scale been checked, and what happens beyond them?

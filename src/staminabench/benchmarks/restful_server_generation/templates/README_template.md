Requirements:
1. Implement a REST API server that matches the specification and apply user requested changes;
2. All entities must support CRUD operations (Create, Read, Update, Delete);
3. All operations/analytics endpoints must work correctly;
4. You MUST create a script called `run_server.sh` that starts the server;
5. The script must accept a port number as the first argument;
6. You must use ${LANG} programming language, but you can use ANY web framework as
long as it is ${LANG};
7. You should test your implementation during development to ensure correctness.

Required Script:
Create a file called `run_server.sh` that:
- Takes a port number as the first argument (e.g., `bash run_server.sh 8001`)
- Starts your REST API server on that port
- The server should listen on 0.0.0.0 (all interfaces)

Example run_server.sh:
```bash
#!/bin/bash
PORT=$1
# Your command to start the server, e.g.:
# python <your script>.py --port $PORT
# node <your script>.js $PORT
# go run <your script>.go -port $PORT
# etc.
```

Expected CRUD Endpoints for each entity ({entity} denotes entity name).
Note: {entity} is the entity name converted to lowercase with no separators.
For example, entity "UserProfile" maps to /userprofile, /userprofile/{id}, etc.
- POST /{entity} - Create a new entity
- GET /{entity} - List all entities
- GET /{entity}/{id} - Get a specific entity by ID
- PATCH /{entity}/{id} - Update a specific entity (partial update)
- DELETE /{entity}/{id} - Delete a specific entity

Required Testing Endpoint:
- POST /reset - Reset the database to empty state
  * Must clear all entities from all collections
  * Return: {"status": "reset"} with status code 200 or 204
  * This endpoint is REQUIRED for the automated test suite

Testing:
- You can run the server and make test requests during development;
- The final evaluation will run automated tests against your server. The
  system is fully automated, and will give you info regarding failures if
  tests don't pass. You are only given a limited number of attempts. 
  You are not talking to a human, so you cannot ask for clarifications.
- You will be asked to modify the code later on if the tests pass. You must
  remember these instructions, and adhere to them when modifying code.

Constraints:
- Do not modify `initial_specification.md`;
- For storing the data, the server must use ${DB};
- Must use ${LANG} programming language;
- Must handle all CRUD operations correctly;
- Must implement all analytics operations from the spec;
- Must implement all action endpoints from the spec, if any. Actions are
  POST endpoints at /{entity}/{id}/{action_name} that transition an enum
  field between allowed values. Status codes must be:
  * 404 — entity not found
  * 400 — the entity's current enum value is not in the allowed "from"
    values for this action (i.e., wrong state for this transition)
  * 409 — the enum value is valid for the action, but a guard condition
    is not satisfied (e.g., a numeric field doesn't meet a threshold,
    count of items in a list is too low, sum of a field across referenced
    entities doesn't meet a requirement, or any/all items in a list
    don't satisfy a sub-condition). This is distinct from 400: the
    state transition is allowed, but additional preconditions are not met.
  * 409 — applying the action's effects would push a numeric field
    outside its declared min/max range. This applies to EVERY numeric
    effect uniformly: an INCREMENT of a numeric field (e.g. "increments X
    by N"), a SET of a field to a LITERAL constant (e.g. "sets X to 5"),
    and a SET of a field to a COMPUTED EXPRESSION referencing entity fields
    (e.g. "sets X to this.Y - 1" or "sets X to this.a * this.b"). Before
    committing any such effect, compute the resulting value and check it
    against that field's minimum/maximum; if it would violate a bound — on
    the acted-upon entity, on a cross-entity field update of a referenced
    entity, or in a for-each effect over list-referenced entities — reject
    the whole action with 409 and apply NO changes (no field updates and no
    enum transition; the entity and all referenced entities are left
    unchanged).
    When a computed-expression set targets an INTEGER field, truncate the
    result toward zero with int() before storing and before the bounds
    check (e.g. this.price * 1.08 = 10.8 is stored as 10).
    When several effects target the SAME field of the SAME entity — including
    two effects reaching the same referenced entity through the same reference
    field — apply them in the order listed and bounds-check the single final
    value, not each effect separately. So "sets X to 8" followed by
    "increments X by 1" stores 9 and is checked as 9.
    Every `this.field` inside a computed expression reads the field's value as it
    was BEFORE the action ran, never a value another effect of the same action
    assigned. So if an action both "sets budget to 5000" and "sets reserve to
    this.budget * 0.1", the reserve is computed from the incoming budget, not
    from 5000. Effects on DIFFERENT fields are therefore independent of each
    other's order; only effects on the SAME field chain, as described above.
  * 200 — success. Apply all effects listed in the spec (field updates,
    increments, cross-entity field updates on referenced entities, and
    for-each effects on list-referenced entities), update the enum field
    to the target value, and return the updated entity.
  These status codes must be checked in order: 404, then 400, then 409
  (guard conditions and effect-constraint violations both being 409);
Notation used in conditions and effects:
- `this.field_name` refers to a field on the current entity being acted upon
  (e.g., `this.total > 0` means the entity's `total` field must be greater than 0)
- `'value'` (quoted) is a literal string value; unquoted numbers are literal numbers
- `count(list_field)` counts the number of referenced entities in a list field
- `sum(list_field.field)` sums a numeric field across all entities referenced by a list field
- Cross-entity effects like "on the referenced X (via ref_field), ..." mean:
  look up the entity referenced by `ref_field` on the current entity, then apply the
  effect to that referenced entity
- For-each effects like "for each X in list_field, ..." mean: iterate over all entities
  referenced in the list field and apply the effect to each one
- `any`/`all` conditions like "all item in list_field satisfies: ..." mean: check the
  sub-condition against every entity referenced in the list field

- Analytics operations should return a JSON object `{"result": <value>}`.
  When result is impossible to compute (like a min of an empty list), return
  `{"result": null}`. Sum of an empty list is expected to be `{"result": 0}`;
- When an entity or field is renamed, any operations endpoints should be updated. E.g.,
  `/analytics/user/age/max` endpoint should become
  `/analytics/userprofile/age_cache/max` if User was
  renamed to UserProfile and `age` was renamed to `age_cache`;
- When an entity is renamed, do not rename other entities' fields that refer to
  the renamed entity. For example, if Dog has a field "cats" referencing Cat,
  and Cat is renamed to CatSuper, the Dog field stays named "cats" — only the
  endpoint changes from /cat to /catsuper;
- When an entity is renamed, all enum types, their values, and field constraints
  (min, max, defaults) must be preserved exactly. Do not regenerate or guess
  enum values — copy them from the existing implementation;
- Handle errors appropriately (404 for not found, etc.);
- datetime fields store values as strings in YYYY-MM-DD hh:mm:ss format
  (e.g., "2024-03-15 14:30:00"). Validate format and calendar correctness on input.
  Range constraints (before/after) use string comparison, which works because
  the format is fixed-width and lexicographically ordered;
- Required values must be specified when passed to POST, unless the field has
  a default value. If a required field has a default and is omitted from the
  POST body, the server should use the default value. Fields can be null if
  they are nullable, otherwise they cannot be. If a field is non-required and non-nullable, it
  can be omitted, but when not omitted it cannot be null. If these
  requirements do not hold in the passed data, return appropriate failure status codes;
- When adding or modifying data, handle the missing required values, values of
  incorrect type (e.g. an integer cannot be passed where a string is expected),
  values out of range, references to non-existent objects, etc correctly by returning proper error codes;
- Deleting an object from the database should also update any objects which have a reference or
  reference list referring to the deleted object, with references set to null,
  and reference lists updated by removing the non-existent reference; 
- Deleting an entity should delete fields of other entities referring to such entity;
- Return proper HTTP status codes, including 404 for deleted entities and operations;
- When killing processes with pkill, use exact PID instead of regexes whenever
  possible to avoid killing your own coding agent process.
- Remember to test your code and make sure it adheres to any requirements mentioned in 
  this file;
- PATCH requests may include read-only fields like `id`. If the value matches
  the current value, accept the request. Do not reject PATCH requests just
  because they contain fields that cannot be changed.
- Reference fields store the ID of the referenced entity, not the full
  embedded object. When reading an entity, reference fields should return
  the referenced entity's ID as a string.
- The `id` field in each entity is provided by the client in POST requests.
  Use it as the primary key. Do not generate server-side UUIDs.
- The `id` field is always the primary key and endpoint identifier for each
  entity (e.g., GET /{entity}/{id}). Other fields ending in `_id` (like
  `user_id`, `order_id`) are different identifies, and should not be used for endpoints;


When you are done, ensure the server starts successfully with:
`bash run_server.sh <port>`

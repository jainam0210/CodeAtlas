(class_declaration name: (identifier) @name) @definition.class
(interface_declaration name: (identifier) @name) @definition.interface
(enum_declaration name: (identifier) @name) @definition.enum
(record_declaration name: (identifier) @name) @definition.class
(annotation_type_declaration name: (identifier) @name) @definition.interface
(method_declaration name: (identifier) @name) @definition.method
(constructor_declaration name: (identifier) @name) @definition.method
(class_body (field_declaration declarator: (variable_declarator name: (identifier) @name)) @definition.variable)
(interface_body (constant_declaration declarator: (variable_declarator name: (identifier) @name)) @definition.constant)

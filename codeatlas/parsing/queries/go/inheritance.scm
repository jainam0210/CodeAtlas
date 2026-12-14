; Go has no inheritance; struct and interface embedding are recorded as `inherits`.
(type_spec type: (struct_type (field_declaration_list (field_declaration !name type: (_) @base.inherits)))) @class
(type_spec type: (interface_type (type_elem (type_identifier) @base.inherits))) @class

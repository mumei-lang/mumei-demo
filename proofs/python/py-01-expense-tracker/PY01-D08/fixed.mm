atom split_second(label: Str) -> Str
    requires: index_of(label, ":") >= 0;
    ensures: (index_of(substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1), ":") < 0 => result == substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1)) && (index_of(substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1), ":") >= 0 => result == substr(substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1), 0, index_of(substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1), ":")));
    body: {
        let rest = substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1);
        if index_of(rest, ":") >= 0 { substr(rest, 0, index_of(rest, ":")) } else { rest }
    }

atom subcategory(label: Str) -> Str
    requires: true;
    ensures: (index_of(label, ":") < 0 => result == label) && (index_of(label, ":") >= 0 => result == substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1));
    body: {
        if index_of(label, ":") >= 0 { substr(label, index_of(label, ":") + 1, len(label) - index_of(label, ":") - 1) } else { label }
    }

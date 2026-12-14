package com.acme.util;

/** Greets someone by name. */
public class Greeter extends BaseGreeter implements Named {
    private final String name;

    public Greeter(String name) {
        this.name = name;
    }

    public String greet() {
        return prefix() + name();
    }

    @Override
    public String name() {
        return name;
    }
}

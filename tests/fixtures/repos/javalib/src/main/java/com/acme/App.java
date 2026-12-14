package com.acme;

import com.acme.util.Greeter;

public class App {
    public static void main(String[] args) {
        Greeter greeter = new Greeter("world");
        System.out.println(greeter.greet());
    }
}

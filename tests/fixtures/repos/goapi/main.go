package main

import (
	"fmt"
	"net/http"

	"example.com/goapi/store"
)

func main() {
	s := store.New()
	http.HandleFunc("/items", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprint(w, s.Count())
	})
	http.ListenAndServe(":8080", nil)
}

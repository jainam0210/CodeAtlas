package store

import "testing"

func TestAdd(t *testing.T) {
	s := New()
	s.Add("a")
	if s.Count() != 1 {
		t.Fatal("want 1")
	}
}

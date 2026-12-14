// Package store keeps items in memory.
package store

// Store holds items.
type Store struct {
	items []string
}

// New returns an empty store.
func New() *Store {
	return &Store{}
}

// Add appends an item.
func (s *Store) Add(x string) {
	s.items = append(s.items, x)
}

// Count returns the number of items.
func (s *Store) Count() int {
	return len(s.items)
}

package main

import (
	"context"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestReplaceStateSnapshotWaitsForWindowsReader(t *testing.T) {
	dir := t.TempDir()
	target := filepath.Join(dir, "state.json")
	temporary := filepath.Join(dir, "snapshot")
	writeTestFile(t, target, []byte("waiting"))
	writeTestFile(t, temporary, []byte("verified"))
	reader, err := os.Open(target)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.Rename(temporary, target); err == nil {
		reader.Close()
		t.Fatal("expected the open reader to prevent replacement")
	}
	closed := time.AfterFunc(100*time.Millisecond, func() { _ = reader.Close() })
	defer func() {
		if closed.Stop() {
			_ = reader.Close()
		}
	}()
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	if err := replaceStateSnapshot(ctx, temporary, target); err != nil {
		t.Fatal(err)
	}
	got, err := os.ReadFile(target)
	if err != nil || string(got) != "verified" {
		t.Fatalf("snapshot = %q, %v", got, err)
	}
}

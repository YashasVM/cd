package main

import (
	"context"
	"errors"
	"os"
	"time"

	"golang.org/x/sys/windows"
)

func replaceStateSnapshot(ctx context.Context, temporary, target string) error {
	// A concurrent status read or filesystem scanner can briefly hold the
	// destination open. Keep the complete snapshot and retry the rename.
	ticker := time.NewTicker(25 * time.Millisecond)
	defer ticker.Stop()
	for {
		err := os.Rename(temporary, target)
		if !errors.Is(err, windows.ERROR_ACCESS_DENIED) && !errors.Is(err, windows.ERROR_SHARING_VIOLATION) {
			return err
		}
		select {
		case <-ctx.Done():
			return err
		case <-ticker.C:
		}
	}
}

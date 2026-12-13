package main

import (
	"bytes"
	"encoding/binary"
	"testing"
)

func TestAssemblerFragmentOwnership(t *testing.T) {
	var a recordAssembler
	header := []byte{'C', 'D', protocolVersion, byte(kindChunk), 0, 0, 0, 0, 0, 0, 0, 1}
	body := bytes.Repeat([]byte{42}, 1+recordTagBytes)
	want := append(bytes.Clone(header), body...)
	for _, b := range header {
		if got, err := a.push([]byte{b}); err != nil || len(got) != 0 {
			t.Fatalf("partial header: %v, %v", got, err)
		}
	}
	piece := append(bytes.Clone(body), want...)
	got, err := a.push(piece)
	clear(piece)
	if err != nil || len(got) != 2 || !bytes.Equal(got[0], want) || !bytes.Equal(got[1], want) {
		t.Fatalf("records alias input or were lost: %v", err)
	}
	binary.BigEndian.PutUint32(header[8:], ^uint32(0))
	if _, err := a.push(header); err == nil {
		t.Fatal("accepted oversized record")
	}
}

func BenchmarkAssembleWebRTC(b *testing.B) {
	record := make([]byte, headerBytes+largeChunkSize+recordTagBytes)
	copy(record, []byte{'C', 'D', protocolVersion, byte(kindChunk)})
	binary.BigEndian.PutUint32(record[8:], largeChunkSize)
	b.SetBytes(largeChunkSize)
	b.ReportAllocs()
	var a recordAssembler
	for b.Loop() {
		for i := 0; i < len(record); i += directPieceSize {
			if _, err := a.push(record[i:min(i+directPieceSize, len(record))]); err != nil {
				b.Fatal(err)
			}
		}
	}
}

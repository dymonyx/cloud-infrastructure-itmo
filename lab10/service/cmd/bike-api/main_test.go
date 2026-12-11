package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"chainwise-lab2/internal/model"
)

func TestHealthHandler(t *testing.T) {
	recorder := httptest.NewRecorder()
	healthHandler(recorder, httptest.NewRequest(http.MethodGet, "/healthz", nil))

	if recorder.Code != http.StatusOK {
		t.Fatalf("health returned HTTP %d", recorder.Code)
	}

	var health model.HealthResponse
	if err := json.NewDecoder(recorder.Body).Decode(&health); err != nil {
		t.Fatal(err)
	}
	if health.Service != serviceName || health.Status != "ok" {
		t.Fatalf("unexpected health response: %+v", health)
	}
}

func TestCheckHandler(t *testing.T) {
	recorder := httptest.NewRecorder()
	checkHandler(recorder, httptest.NewRequest(http.MethodGet, "/bike/check", nil))

	if recorder.Code != http.StatusOK {
		t.Fatalf("bike check returned HTTP %d", recorder.Code)
	}

	var check model.BikeCheckResponse
	if err := json.NewDecoder(recorder.Body).Decode(&check); err != nil {
		t.Fatal(err)
	}
	if check.Recommendation == "" || check.Priority != "normal" {
		t.Fatalf("unexpected bike check response: %+v", check)
	}
}

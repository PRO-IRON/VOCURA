CREATE INDEX events_appointment_mutations ON events(call_id) WHERE type = 'appointment.mutated';
CREATE INDEX calls_by_start ON calls(started_at DESC, id);

-- Practice bookings. The shop is a map listing that never hears about it. The owner is a hash of the chat.
CREATE TABLE IF NOT EXISTS demo_bookings (
  id TEXT PRIMARY KEY, owner TEXT NOT NULL, shop TEXT NOT NULL, service TEXT NOT NULL,
  starts INTEGER NOT NULL, created INTEGER NOT NULL, cancelled INTEGER
);
-- Two drivers can never hold the same time.
CREATE UNIQUE INDEX IF NOT EXISTS demo_booking_slot ON demo_bookings(shop,starts) WHERE cancelled IS NULL;
CREATE INDEX IF NOT EXISTS demo_booking_owner ON demo_bookings(owner);
CREATE INDEX IF NOT EXISTS demo_booking_created ON demo_bookings(created);

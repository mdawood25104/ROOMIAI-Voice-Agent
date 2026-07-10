import { NextResponse } from 'next/server';
import { Pool } from 'pg';

export const revalidate = 0;

// Parse the DATABASE_URL (same one the Python agent uses)
// Format: postgresql+asyncpg://user:pass@host:port/db
// We strip the "+asyncpg" part for the pg driver
const RAW_URL = process.env.DATABASE_URL || '';
const DATABASE_URL = RAW_URL.replace('postgresql+asyncpg://', 'postgresql://');

let pool: Pool | null = null;

function getPool(): Pool {
  if (!pool && DATABASE_URL) {
    pool = new Pool({
      connectionString: DATABASE_URL,
      ssl: { rejectUnauthorized: false },
      max: 3,
      idleTimeoutMillis: 10000,
    });
  }
  return pool!;
}

export async function GET() {
  if (!DATABASE_URL) {
    return NextResponse.json(
      { bookings: [], error: 'DATABASE_URL not configured' },
      { status: 200, headers: { 'Cache-Control': 'no-store' } }
    );
  }

  try {
    const db = getPool();
    const result = await db.query(`
      SELECT
        b.id,
        b.confirmation_number,
        b.guest_name,
        b.email,
        b.phone,
        b.check_in,
        b.check_out,
        b.nights,
        b.num_guests,
        b.rate_per_night,
        b.room_total,
        b.services_total,
        b.taxes,
        b.grand_total,
        b.status,
        b.cancellation_reference,
        b.cancellation_reason,
        b.cancelled_at,
        b.created_at,
        b.updated_at,
        rt.name AS room_type_name,
        rt.code AS room_type_code,
        COALESCE(
          (
            SELECT json_agg(
              json_build_object(
                'name', s.name,
                'code', s.code,
                'line_total', bs.line_total
              )
              ORDER BY s.name
            )
            FROM booking_services bs
            JOIN services s ON bs.service_id = s.id
            WHERE bs.booking_id = b.id
          ),
          '[]'::json
        ) AS services
      FROM bookings b
      LEFT JOIN room_types rt ON b.room_type_id = rt.id
      ORDER BY b.created_at DESC
    `);

    const bookings = result.rows.map((row) => ({
      ...row,
      rate_per_night: parseFloat(row.rate_per_night) || 0,
      room_total: parseFloat(row.room_total) || 0,
      services_total: parseFloat(row.services_total) || 0,
      taxes: parseFloat(row.taxes) || 0,
      grand_total: parseFloat(row.grand_total) || 0,
      services: Array.isArray(row.services)
        ? row.services.map((s: { name: string; code: string; line_total: string | number }) => ({
          ...s,
          line_total: parseFloat(String(s.line_total)) || 0,
        }))
        : [],
    }));

    return NextResponse.json(
      { bookings },
      { headers: { 'Cache-Control': 'no-store' } }
    );
  } catch (error) {
    console.error('Failed to fetch bookings:', error);
    return NextResponse.json(
      { bookings: [], error: String(error) },
      { status: 500 }
    );
  }
}

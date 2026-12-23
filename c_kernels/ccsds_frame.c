/*
 * ccsds_frame.c — CRC-16/CCITT-FALSE & zero-alloc CCSDS-inspired binary framing.
 *
 * Matches `spacelab/bus/protocol.py` byte-for-byte so Python ground stations
 * and C flight software can exchange verified binary telemetry packets!
 */
#include "spacelab_kernels.h"

#include <string.h>

uint16_t sl_crc16_ccitt(const uint8_t *data, size_t len) {
    uint16_t crc = 0xFFFFU;
    if (!data) {
        return crc;
    }
    for (size_t i = 0; i < len; ++i) {
        crc ^= (uint16_t)data[i] << 8;
        for (int b = 0; b < 8; ++b) {
            if (crc & 0x8000U) {
                crc = (uint16_t)((crc << 1) ^ 0x1021U);
            } else {
                crc = (uint16_t)(crc << 1);
            }
        }
    }
    return crc;
}

static void write_be16(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)((v >> 8) & 0xFFU);
    p[1] = (uint8_t)(v & 0xFFU);
}

static void write_be32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)((v >> 24) & 0xFFU);
    p[1] = (uint8_t)((v >> 16) & 0xFFU);
    p[2] = (uint8_t)((v >> 8) & 0xFFU);
    p[3] = (uint8_t)(v & 0xFFU);
}

static uint16_t read_be16(const uint8_t *p) {
    return (uint16_t)(((uint16_t)p[0] << 8) | (uint16_t)p[1]);
}

static uint32_t read_be32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24)
         | ((uint32_t)p[1] << 16)
         | ((uint32_t)p[2] << 8)
         | (uint32_t)p[3];
}

size_t sl_ccsds_pack(
    uint16_t apid,
    uint16_t seq,
    const uint8_t *payload,
    uint16_t payload_len,
    uint8_t *out_buf,
    size_t out_cap
) {
    if (!out_buf || apid > 0x07FFU) {
        return 0;
    }
    if (payload_len > 0 && !payload) {
        return 0;
    }
    const size_t total = SL_CCSDS_HEADER_LEN + (size_t)payload_len + SL_CCSDS_TRAILER_LEN;
    if (total > out_cap) {
        return 0;
    }

    write_be32(out_buf, SL_CCSDS_SYNC);
    write_be16(out_buf + 4, (uint16_t)(apid & 0x07FFU));
    write_be16(out_buf + 6, (uint16_t)(seq & 0x3FFFU));
    write_be16(out_buf + 8, payload_len);

    if (payload_len > 0) {
        memcpy(out_buf + SL_CCSDS_HEADER_LEN, payload, payload_len);
    }

    const uint16_t crc = sl_crc16_ccitt(out_buf + 4, (SL_CCSDS_HEADER_LEN - 4U) + payload_len);
    write_be16(out_buf + SL_CCSDS_HEADER_LEN + payload_len, crc);
    return total;
}

int sl_ccsds_unpack(
    const uint8_t *frame,
    size_t frame_len,
    uint16_t *apid_out,
    uint16_t *seq_out,
    const uint8_t **payload_out,
    uint16_t *payload_len_out
) {
    if (!frame || frame_len < SL_CCSDS_HEADER_LEN + SL_CCSDS_TRAILER_LEN) {
        return -1;
    }
    const uint32_t sync = read_be32(frame);
    if (sync != SL_CCSDS_SYNC) {
        return -1;
    }
    const uint16_t apid = read_be16(frame + 4) & 0x07FFU;
    const uint16_t seq = read_be16(frame + 6) & 0x3FFFU;
    const uint16_t plen = read_be16(frame + 8);
    if (frame_len != SL_CCSDS_HEADER_LEN + (size_t)plen + SL_CCSDS_TRAILER_LEN) {
        return -1;
    }

    const uint16_t recv_crc = read_be16(frame + SL_CCSDS_HEADER_LEN + plen);
    const uint16_t calc_crc = sl_crc16_ccitt(frame + 4, (SL_CCSDS_HEADER_LEN - 4U) + plen);

    if (apid_out) *apid_out = apid;
    if (seq_out) *seq_out = seq;
    if (payload_out) *payload_out = frame + SL_CCSDS_HEADER_LEN;
    if (payload_len_out) *payload_len_out = plen;
    return (recv_crc == calc_crc) ? 1 : 0;
}

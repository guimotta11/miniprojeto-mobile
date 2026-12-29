package com.example.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class CepValidationTest {
    @Test
    fun preservesLeadingZeroAndNormalizesHyphen() {
        assertEquals("01001000", normalizeCep("01001-000"))
        assertEquals("01001000", normalizeCep("01001000"))
    }

    @Test
    fun rejectsInvalidCep() {
        listOf("1234567", "123456789", "0100A000", "01001 000", "").forEach {
            assertNull(normalizeCep(it))
        }
    }
}

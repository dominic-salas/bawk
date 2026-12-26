package app.bawk.voice

import app.bawk.voice.speech.ModelState
import app.bawk.voice.speech.SpeechModel
import java.io.ByteArrayOutputStream
import java.io.File
import java.security.MessageDigest
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okio.Buffer
import org.apache.commons.compress.archivers.tar.TarArchiveEntry
import org.apache.commons.compress.archivers.tar.TarArchiveOutputStream
import org.apache.commons.compress.compressors.bzip2.BZip2CompressorOutputStream
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class SpeechModelTest {
    @get:Rule val folder = TemporaryFolder()
    private val server = MockWebServer()

    @Before fun start() = server.start()
    @After fun stop() = server.close()

    private val names = listOf("encoder.int8.onnx", "encoder.int8.weights", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt")

    private fun archive(files: List<String> = names): ByteArray {
        val out = ByteArrayOutputStream()
        TarArchiveOutputStream(BZip2CompressorOutputStream(out)).use { tar ->
            for (name in listOf("../../evil.txt") + files) {
                val data = "content of $name".toByteArray()
                tar.putArchiveEntry(TarArchiveEntry("model/$name").apply { size = data.size.toLong() })
                tar.write(data)
                tar.closeArchiveEntry()
            }
        }
        return out.toByteArray()
    }

    private fun model(data: ByteArray, space: Long = Long.MAX_VALUE) = SpeechModel(
        folder.root, server.url("/m").toString(),
        MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { "%02x".format(it) }, { space },
    )

    private fun SpeechModel.result(): ModelState = runBlocking {
        download()
        withTimeout(10_000) { state.first { it == ModelState.Ready || it is ModelState.Failed } }
    }

    private fun serve(data: ByteArray, code: Int = 200) = server.enqueue(MockResponse.Builder().code(code).body(Buffer().write(data)).build())

    @Test fun `the model is fetched, checked and unpacked, and nothing else is`() {
        val data = archive()
        serve(data)
        val model = model(data)
        assertEquals(ModelState.Ready, model.result())
        assertEquals(names.sorted(), model.folder()!!.list()!!.sorted())
        assertEquals("content of tokens.txt", File(model.folder(), "tokens.txt").readText())
        assertFalse(folder.root.walk().any { it.name == "evil.txt" })
        assertEquals(ModelState.Ready, model(data).state.value)
        model.delete()
        assertEquals(null, model.folder())
    }

    @Test fun `a cut off download goes on from where it stopped`() {
        val data = archive()
        File(folder.root, "speech").mkdirs()
        val model = model(data)
        // The first part arrived before the connection dropped.
        File(folder.root, "speech/sherpa-onnx-nemo-parakeet-unified-en-0.6b-int8-non-streaming.download").writeBytes(data.copyOf(50))
        serve(data.copyOfRange(50, data.size), 206)
        assertEquals(ModelState.Ready, model.result())
        assertEquals("bytes=50-", server.takeRequest().headers["Range"])
    }

    @Test fun `a damaged file is thrown away`() {
        val data = archive()
        serve(data.copyOf().also { it[20] = 9 })
        val model = model(data)
        assertEquals("The download was damaged. Try again", (model.result() as ModelState.Failed).reason)
        assertFalse(model.isPartial)
    }

    @Test fun `a full phone is told before anything is fetched`() {
        val model = model(archive(), space = 1000)
        assertTrue((model.result() as ModelState.Failed).reason.startsWith("Free up"))
        assertEquals(0, server.requestCount)
    }
}

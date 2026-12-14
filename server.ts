import 'dotenv/config';
import cors from 'cors';
import express, { type NextFunction, type Request, type Response } from 'express';
import path from 'path';
import { fileURLToPath } from 'url';
import { GoogleGenAI, Type } from '@google/genai';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.PORT) || 3000;

function parseAllowedOrigins(): Set<string> {
  const raw = process.env.CORS_ORIGINS || 'http://localhost:3000,http://localhost:5173';
  const origins = raw
    .split(',')
    .map((origin) => origin.trim())
    .filter((origin) => origin.length > 0 && origin !== '*');

  if (process.env.APP_URL) {
    try {
      origins.push(new URL(process.env.APP_URL).origin);
    } catch {
      // ignore invalid APP_URL
    }
  }
  return new Set(origins);
}

function getValidatedBackendUrl(): string | null {
  const raw = process.env.BACKEND_API_URL?.trim();
  if (!raw) return null;
  try {
    const parsed = new URL(raw);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
      return null;
    }
    return parsed.origin;
  } catch {
    return null;
  }
}

function getAiClient(): GoogleGenAI {
  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey) {
    throw new Error('GEMINI_API_KEY is not configured in environment secrets.');
  }
  return new GoogleGenAI({
    apiKey,
    httpOptions: {
      headers: {
        'User-Agent': 'aistudio-build',
      },
    },
  });
}

function formatGeminiError(err: unknown): { status: number; message: string } {
  const msg = err instanceof Error ? err.message : String(err);
  if (
    msg.includes('API_KEY_INVALID') ||
    msg.includes('PERMISSION_DENIED') ||
    msg.includes('not configured')
  ) {
    return {
      status: 401,
      message: 'Gemini API key is missing or invalid. Please check Settings > Secrets.',
    };
  }
  if (msg.includes('RESOURCE_EXHAUSTED') || msg.includes('429')) {
    return {
      status: 429,
      message: 'Gemini API rate limit or quota reached. Please try again shortly.',
    };
  }
  return { status: 500, message: 'Investigation analysis failed.' };
}

async function readRawRequestBody(req: Request): Promise<Buffer | undefined> {
  if (['GET', 'HEAD'].includes(req.method.toUpperCase())) {
    return undefined;
  }
  const chunks: Buffer[] = [];
  for await (const chunk of req) {
    chunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk));
  }
  return Buffer.concat(chunks);
}

async function proxyToFastApi(
  backendOrigin: string,
  req: Request,
  res: Response
): Promise<void> {
  const targetUrl = new URL(req.originalUrl, backendOrigin);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 60_000);

  try {
    const rawBody = await readRawRequestBody(req);
    const forwardHeaders: Record<string, string> = {
      Accept: req.headers.accept || 'application/json',
    };
    if (typeof req.headers['content-type'] === 'string') {
      forwardHeaders['Content-Type'] = req.headers['content-type'];
    }
    if (typeof req.headers.authorization === 'string') {
      forwardHeaders['Authorization'] = req.headers.authorization;
    }

    const upstream = await fetch(targetUrl, {
      method: req.method,
      headers: forwardHeaders,
      body: rawBody ? new Uint8Array(rawBody) : undefined,
      signal: controller.signal,
    });

    const contentType = upstream.headers.get('content-type');
    const contentDisposition = upstream.headers.get('content-disposition');
    if (contentType) {
      res.setHeader('Content-Type', contentType);
    }
    if (contentDisposition) {
      res.setHeader('Content-Disposition', contentDisposition);
    }

    const buffer = Buffer.from(await upstream.arrayBuffer());
    res.status(upstream.status).send(buffer);
  } catch {
    res.status(503).json({
      error: 'FastAPI backend service is unreachable. Start backend/ or check BACKEND_API_URL.',
      code: 'BACKEND_UNAVAILABLE',
    });
  } finally {
    clearTimeout(timer);
  }
}

async function startServer() {
  const app = express();
  const allowedOrigins = parseAllowedOrigins();
  const backendOrigin = getValidatedBackendUrl();

  app.disable('x-powered-by');

  app.use(
    cors({
      origin(origin, callback) {
        // Allow same-origin requests, curl/server checks (no Origin header), or explicit allowlist
        if (!origin || allowedOrigins.has(origin)) {
          callback(null, true);
          return;
        }
        callback(null, false);
      },
      credentials: true,
      methods: ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'],
      allowedHeaders: ['Authorization', 'Content-Type', 'X-Request-ID'],
    })
  );

  // Proxy REST persistence and auth routes (/api/auth*, /api/cases*) to FastAPI before express.json()
  // so multipart/form-data file uploads and binary downloads pass through unaltered.
  const fastApiProxyHandler = async (req: Request, res: Response) => {
    if (!backendOrigin) {
      res.status(503).json({
        error: 'FastAPI backend proxy is not configured. Set BACKEND_API_URL to forward requests.',
        code: 'BACKEND_NOT_CONFIGURED',
      });
      return;
    }
    await proxyToFastApi(backendOrigin, req, res);
  };

  app.use('/api/auth', fastApiProxyHandler);
  app.use('/api/cases', fastApiProxyHandler);
  app.use('/api/health/benchmarks', fastApiProxyHandler);

  app.use(express.json({ limit: '4mb' }));

  const healthHandler = async (_req: Request, res: Response) => {
    let backendStatus: { reachable: boolean; databaseConnected?: boolean } | undefined;

    if (backendOrigin) {
      try {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 2500);
        const upstream = await fetch(`${backendOrigin}/api/health`, {
          signal: controller.signal,
        });
        clearTimeout(timer);
        if (upstream.ok) {
          const data = (await upstream.json()) as { database_connected?: boolean };
          backendStatus = {
            reachable: true,
            databaseConnected: Boolean(data.database_connected),
          };
        } else {
          backendStatus = { reachable: false };
        }
      } catch {
        backendStatus = { reachable: false };
      }
    }

    res.json({
      status: 'ok',
      ok: true,
      service: 'AI Detective Preview Server',
      hasKey: Boolean(process.env.GEMINI_API_KEY),
      backendProxyConfigured: Boolean(backendOrigin),
      ...(backendStatus ? { backend: backendStatus } : {}),
      timestamp: new Date().toISOString(),
    });
  };

  app.get('/api/health', healthHandler);
  app.get('/health', healthHandler);

  // Guard legacy Gemini endpoints only when REQUIRE_AUTH=true is explicitly enabled
  const requireAuthenticatedPreviewCaller = async (
    req: Request,
    res: Response,
    next: NextFunction
  ) => {
    if (process.env.REQUIRE_AUTH !== 'true') {
      next();
      return;
    }
    const authHeader = req.headers.authorization;
    if (!authHeader || !authHeader.startsWith('Bearer ')) {
      res.status(401).json({
        error: 'Authentication required. Sign in through the FastAPI workspace.',
        code: 'AUTHENTICATION_REQUIRED',
      });
      return;
    }
    if (!backendOrigin) {
      res.status(503).json({
        error: 'Authentication backend is unavailable to verify session.',
        code: 'BACKEND_NOT_CONFIGURED',
      });
      return;
    }
    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 3000);
      const meRes = await fetch(`${backendOrigin}/api/auth/me`, {
        headers: { Authorization: authHeader },
        signal: controller.signal,
      });
      clearTimeout(timer);
      if (!meRes.ok) {
        res.status(401).json({ error: 'Invalid or expired session token.', code: 'INVALID_TOKEN' });
        return;
      }
      next();
    } catch {
      res.status(503).json({ error: 'Authentication verification failed.', code: 'AUTH_UNAVAILABLE' });
    }
  };

  app.use('/api/investigate', requireAuthenticatedPreviewCaller);
  app.use('/api/evidence/extract', requireAuthenticatedPreviewCaller);

  app.post('/api/investigate/chat', async (req, res) => {
    try {
      const { caseContext, history, question } = req.body as {
        caseContext: unknown;
        history?: Array<{ role: string; text: string }>;
        question: string;
      };

      if (!question || !question.trim()) {
        res.status(400).json({ error: 'Question is required.', code: 'VALIDATION_ERROR' });
        return;
      }

      const ai = getAiClient();
      const response = await ai.models.generateContent({
        model: 'gemini-4-hydrogen',
        contents: JSON.stringify({
          caseContext,
          previousTurns: history ?? [],
          investigatorQuestion: question,
        }),
        config: {
          systemInstruction:
            'You are an objective forensic investigation analyst for AI Detective. ' +
            'Strictly ground every factual claim in the provided caseContext evidence IDs (e.g., EV-029, EV-011). ' +
            'Separate Verified Facts (with exact evidence IDs), Assumptions & Insufficient Evidence (gaps, uncorroborated custody, sensor blind spots), and Speculation (plausible hypotheses that are not yet proven). ' +
            'Never imply guilt from contradictions alone. Keep responses crisp, analytical, and directly tied to the case records.',
          responseMimeType: 'application/json',
          responseSchema: {
            type: Type.OBJECT,
            properties: {
              verifiedFacts: {
                type: Type.STRING,
                description:
                  'Objective facts directly supported by cited evidence IDs in brackets like [EV-029].',
              },
              assumptionsAndGaps: {
                type: Type.STRING,
                description: 'What remains unproven, missing logs, or assumptions not yet verified.',
              },
              speculation: {
                type: Type.STRING,
                description:
                  'Carefully labeled alternative explanations or hypotheses requiring verification.',
              },
              citedIds: {
                type: Type.ARRAY,
                items: { type: Type.STRING },
                description: 'List of exact EV-XXX document IDs referenced in the synthesis.',
              },
            },
            required: ['verifiedFacts', 'assumptionsAndGaps', 'speculation', 'citedIds'],
          },
        },
      });

      const parsed = JSON.parse((response.text ?? '{}').trim());
      res.json(parsed);
    } catch (err) {
      const { status, message } = formatGeminiError(err);
      res.status(status).json({ error: message });
    }
  });

  app.post('/api/evidence/extract', async (req, res) => {
    try {
      const { caseTitle, fileName, fileType, rawContent } = req.body as {
        caseTitle: string;
        fileName: string;
        fileType: string;
        rawContent: string;
      };

      if (!fileName || !rawContent) {
        res.status(400).json({
          error: 'File name and content are required for extraction.',
          code: 'VALIDATION_ERROR',
        });
        return;
      }

      const ai = getAiClient();
      const response = await ai.models.generateContent({
        model: 'gemini-4-hydrogen',
        contents: `Case: ${caseTitle}\nFile: ${fileName} (${fileType})\n\nContent:\n${rawContent.slice(0, 12000)}`,
        config: {
          systemInstruction:
            'You are a forensic evidence ingestion parser. Extract structured claims, entities, locations, and chronological events from the uploaded document. ' +
            'Classify verification status accurately: "verified" for machine logs/assays/receipts, "witness" for interviews/statements, "approximate" for rough times, "unknown" if no timestamp exists.',
          responseMimeType: 'application/json',
          responseSchema: {
            type: Type.OBJECT,
            properties: {
              summary: { type: Type.STRING },
              sourceStatus: {
                type: Type.STRING,
                description: 'One of: Verified, Witness Claim, Forensic Assay',
              },
              suspect: { type: Type.STRING },
              location: { type: Type.STRING },
              extractedClaims: {
                type: Type.ARRAY,
                items: {
                  type: Type.OBJECT,
                  properties: {
                    text: { type: Type.STRING },
                    citation: { type: Type.STRING },
                  },
                  required: ['text', 'citation'],
                },
              },
              timelineEvents: {
                type: Type.ARRAY,
                items: {
                  type: Type.OBJECT,
                  properties: {
                    time: { type: Type.STRING },
                    title: { type: Type.STRING },
                    actor: { type: Type.STRING },
                    location: { type: Type.STRING },
                    verification: {
                      type: Type.STRING,
                      description: 'One of: verified, witness, conflicting, approximate, unknown',
                    },
                  },
                  required: ['time', 'title', 'actor', 'location', 'verification'],
                },
              },
              entities: {
                type: Type.ARRAY,
                items: { type: Type.STRING },
              },
            },
            required: [
              'summary',
              'sourceStatus',
              'suspect',
              'location',
              'extractedClaims',
              'timelineEvents',
              'entities',
            ],
          },
        },
      });

      const parsed = JSON.parse((response.text ?? '{}').trim());
      res.json(parsed);
    } catch (err) {
      const { status, message } = formatGeminiError(err);
      res.status(status).json({ error: message });
    }
  });

  app.post('/api/investigate/contradictions', async (req, res) => {
    try {
      const { caseContext } = req.body as { caseContext: unknown };
      const ai = getAiClient();
      const response = await ai.models.generateContent({
        model: 'gemini-4-hydrogen',
        contents: JSON.stringify(caseContext),
        config: {
          systemInstruction:
            'Analyze the provided case evidence and timeline for objective factual contradictions (e.g., an alibi statement vs an electronic access log or email timestamp). ' +
            'Return up to 3 high-signal contradictions not already covered or refined based on current documents. Contradictions do not imply guilt.',
          responseMimeType: 'application/json',
          responseSchema: {
            type: Type.ARRAY,
            items: {
              type: Type.OBJECT,
              properties: {
                suspect: { type: Type.STRING },
                status: { type: Type.STRING, description: 'Confirmed or Possible' },
                claimA: { type: Type.STRING },
                sourceA: { type: Type.STRING },
                claimB: { type: Type.STRING },
                sourceB: { type: Type.STRING },
                explanation: { type: Type.STRING },
                note: { type: Type.STRING },
              },
              required: [
                'suspect',
                'status',
                'claimA',
                'sourceA',
                'claimB',
                'sourceB',
                'explanation',
                'note',
              ],
            },
          },
        },
      });

      const parsed = JSON.parse((response.text ?? '[]').trim());
      res.json(parsed);
    } catch (err) {
      const { status, message } = formatGeminiError(err);
      res.status(status).json({ error: message });
    }
  });

  app.post('/api/investigate/report', async (req, res) => {
    try {
      const { caseContext, nextVersion } = req.body as {
        caseContext: unknown;
        nextVersion: string;
      };
      const ai = getAiClient();
      const response = await ai.models.generateContent({
        model: 'gemini-4-hydrogen',
        contents: JSON.stringify({ caseContext, targetVersion: nextVersion }),
        config: {
          systemInstruction:
            'Compile an objective, evidence-backed Final Investigation Report synthesis grounded strictly in the provided case evidence, timeline, suspects, and contradictions.',
          responseMimeType: 'application/json',
          responseSchema: {
            type: Type.OBJECT,
            properties: {
              confidence: { type: Type.STRING },
              summary: { type: Type.STRING },
              evidenceWindowSummary: { type: Type.STRING },
              hypothesis: { type: Type.STRING },
              supportingEvidence: { type: Type.STRING },
              counterEvidence: { type: Type.STRING },
              unresolvedQuestions: { type: Type.STRING },
            },
            required: [
              'confidence',
              'summary',
              'evidenceWindowSummary',
              'hypothesis',
              'supportingEvidence',
              'counterEvidence',
              'unresolvedQuestions',
            ],
          },
        },
      });

      const parsed = JSON.parse((response.text ?? '{}').trim());
      res.json(parsed);
    } catch (err) {
      const { status, message } = formatGeminiError(err);
      res.status(status).json({ error: message });
    }
  });

  app.post('/api/investigate/reinvestigate', async (req, res) => {
    try {
      const { caseContext, newEvidence } = req.body as {
        caseContext: unknown;
        newEvidence: unknown;
      };
      const ai = getAiClient();
      const response = await ai.models.generateContent({
        model: 'gemini-4-hydrogen',
        contents: JSON.stringify({ caseContext, newEvidence }),
        config: {
          systemInstruction:
            'Recompute case relationships, contradictions, and suspect assessments after ingesting post-report evidence. Produce a concise delta summary.',
          responseMimeType: 'application/json',
          responseSchema: {
            type: Type.OBJECT,
            properties: {
              newRelationships: { type: Type.STRING },
              updatedContradictions: { type: Type.STRING },
              changedAssessments: { type: Type.STRING },
              updatedHypothesis: { type: Type.STRING },
              updatedConfidence: { type: Type.STRING },
            },
            required: [
              'newRelationships',
              'updatedContradictions',
              'changedAssessments',
              'updatedHypothesis',
              'updatedConfidence',
            ],
          },
        },
      });

      const parsed = JSON.parse((response.text ?? '{}').trim());
      res.json(parsed);
    } catch (err) {
      const { status, message } = formatGeminiError(err);
      res.status(status).json({ error: message });
    }
  });

  // Catch unknown /api/* routes with consistent JSON 404
  app.use('/api', (_req, res) => {
    res.status(404).json({ error: 'API endpoint not found.', code: 'NOT_FOUND' });
  });

  if (process.env.NODE_ENV !== 'production') {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.resolve(__dirname, 'dist');
    app.use(express.static(distPath));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distPath, 'index.html'));
    });
  }

  // Centralized sanitized error handler
  app.use((err: unknown, _req: Request, res: Response, _next: NextFunction) => {
    if (err instanceof SyntaxError && 'status' in err) {
      res.status(400).json({ error: 'Malformed JSON request body.', code: 'INVALID_JSON' });
      return;
    }
    console.error('Unhandled Express error:', err);
    res.status(500).json({ error: 'Internal server error.', code: 'INTERNAL_SERVER_ERROR' });
  });

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`AI Detective server running on http://0.0.0.0:${PORT}`);
  });
}

startServer().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});

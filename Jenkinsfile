pipeline {
  agent any

  options {
    buildDiscarder(logRotator(numToKeepStr: '20'))
  }

  environment {
    PYTHON = 'python3'
    VENV = '.venv-ci'
    CODE_ASSISTANT_ARTIFACTS = 'artifacts/code-assistant'
    REVIEWER_REGRESSION_ARTIFACT = 'artifacts/reviewer-regression.json'
  }

  stages {
    stage('Checkout') {
      steps {
        checkout scm
        sh 'git status --short'
      }
    }

    stage('Install Python') {
      steps {
        sh '''
          set -eu
          "${PYTHON}" -m venv "${VENV}"
          . "${VENV}/bin/activate"
          python -m pip install --upgrade pip
          python -m pip install -e ".[dev]"
        '''
      }
    }

    stage('Lint') {
      steps {
        sh '''
          set -eu
          . "${VENV}/bin/activate"
          python -m ruff check src tests
        '''
      }
    }

    stage('Unit Tests') {
      steps {
        sh '''
          set -eu
          . "${VENV}/bin/activate"
          python -m pytest
        '''
      }
    }

    stage('Code Assistant Review') {
      steps {
        sh '''
          set -eu
          . "${VENV}/bin/activate"
          mkdir -p "${CODE_ASSISTANT_ARTIFACTS}"

          if [ -n "${CHANGE_TARGET:-}" ]; then
            git fetch origin "${CHANGE_TARGET}" || true
            BASE="$(git merge-base HEAD "origin/${CHANGE_TARGET}" || git rev-parse HEAD~1)"
          else
            BASE="$(git rev-parse HEAD~1 2>/dev/null || git rev-parse HEAD)"
          fi

          code-assistant review \
            --repo . \
            --base "${BASE}" \
            --format json \
            --artifacts "${CODE_ASSISTANT_ARTIFACTS}"

          code-assistant test \
            --repo . \
            --base "${BASE}" \
            --target changed \
            --dry-run \
            --artifacts "${CODE_ASSISTANT_ARTIFACTS}"
        '''
      }
    }

    stage('Reviewer Regression') {
      steps {
        sh '''
          set -eu
          . "${VENV}/bin/activate"
          mkdir -p artifacts
          python scripts/run_reviewer_regression.py \
            --fixtures evals/reviewer_regression \
            --out "${REVIEWER_REGRESSION_ARTIFACT}"
        '''
      }
    }

    stage('Frontend Build') {
      when {
        expression { fileExists('frontend/package-lock.json') }
      }
      steps {
        dir('frontend') {
          sh '''
            set -eu
            npm ci
            npm run build
          '''
        }
      }
    }
  }

  post {
    always {
      archiveArtifacts artifacts: 'artifacts/**/*.json, artifacts/**/*.log, artifacts/**/*.md', allowEmptyArchive: true
    }
  }
}

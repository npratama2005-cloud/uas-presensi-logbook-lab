pipeline {
    agent any

    triggers {
        githubPush()
    }

    options {
        skipDefaultCheckout(true)
        disableConcurrentBuilds()
        timeout(time: 15, unit: 'MINUTES')
    }

    stages {
        stage('Checkout SCM') {
            steps {
                checkout scm
                sh 'git log -1 --oneline'
            }
        }

        stage('Syntax & Integrity Test') {
            steps {
                sh 'python3 -m py_compile backend/*.py'
                sh 'docker compose config --quiet'
            }
        }

        stage('Build & Scale Deploy') {
            steps {
                sh 'docker compose up -d --build --wait --scale backend=2'
                // supaya Nginx membaca IP replika yang baru
                sh 'docker compose exec -T nginx nginx -s reload'
            }
        }

        stage('Health Check Verification') {
            steps {
                // APP_URL diisi di jenkins/docker-compose.yml karena localhost
                // di dalam kontainer Jenkins bukan localhost laptop
                sh '''
                    URL="${APP_URL:-http://localhost:8088}"
                    curl -f --retry 10 --retry-delay 3 --retry-all-errors "$URL/health"
                    curl -f -o /dev/null "$URL/"
                '''
            }
        }
    }

    post {
        always {
            sh 'docker compose ps || true'
        }
        failure {
            sh 'docker compose logs --tail=50 || true'
        }
    }
}

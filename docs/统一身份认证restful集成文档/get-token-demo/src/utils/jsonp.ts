import jsonp from 'jsonp'

export function jsonpPromise<T>(url: string, options?: jsonp.Options): Promise<T> {
    return new Promise((resolve: any, reject: any) => {
        jsonp(url, options || {}, (err: any, data: any) => {
            if (err) {
                reject(err);
            } else {
                resolve(data);
            }
        });
    });
}